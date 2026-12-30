import json
import re
from pathlib import Path

from pydantic import Field, TypeAdapter, ValidationError

from rulepack.core.models.hook import (
    BlockedPlan,
    FlatHandler,
    HarnessSetup,
    HookEvent,
    HookFile,
    HookFileRead,
    HookRegistration,
    SettingsChange,
    SettingsPlan,
    UnreadableHookFile,
)
from rulepack.core.ports import HookSetupPorts
from rulepack.core.shared import StrictModel, describe_validation_error

from .hook_files import (
    HOOK_FILE,
    HOOK_SET,
    ParsedEntry,
    chains_commands,
    collect_places,
    format_hook_location,
    parse_hook_file,
    parse_rulepack_command,
    select_tables,
)

ENTRY_DICTS = TypeAdapter(list[dict[str, object]])


def render_settings(*, document: dict[str, object], like: str) -> str:
    """Keep the original JSON byte order mark, indentation and line endings."""
    prefix = "﻿" if like.startswith("﻿") else ""
    like = like.removeprefix(prefix)
    indented = re.search(r"^[ \t]+(?=\S)", like, re.MULTILINE)
    indent = indented.group() if indented else 2
    text = prefix + json.dumps(document, indent=indent, ensure_ascii=False)
    if not like.strip() or like.endswith("\n"):
        text += "\n"
    return text.replace("\n", "\r\n") if "\r\n" in like else text


class ScopeReading(StrictModel):
    project: Path = Field(description="Project root the hook files belong to.")
    chosen: list[HookFileRead] = Field(description="Hook files of the chosen scope.")
    other: list[HookFileRead] = Field(description="Hook files of the other scope.")
    errors: list[str] = Field(description="Why chosen files could not be read.")


def read_scopes(
    *,
    harness: HarnessSetup,
    user_scope: bool,
    directory: Path,
    home: Path,
    ports: HookSetupPorts,
) -> ScopeReading:
    """Both scopes' hook files under the project root, and the chosen scope's errors."""
    project = ports.projects.locate(directory).git_root or directory
    raw_chosen, raw_other = ports.hook_files.read_raw_scopes(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    chosen = [parse_hook_file(raw) for raw in raw_chosen]
    return ScopeReading(
        project=project,
        chosen=chosen,
        other=[parse_hook_file(raw) for raw in raw_other],
        errors=describe_errors(hook_files=chosen, project=project, home=home),
    )


def describe_errors(
    *, hook_files: list[HookFileRead], project: Path, home: Path
) -> list[str]:
    """Why each unreadable file could not be read."""
    messages: list[str] = []
    for hook_file in hook_files:
        if not isinstance(hook_file, UnreadableHookFile):
            continue
        error = hook_file.error
        location = format_hook_location(path=hook_file.path, project=project, home=home)
        reason = (
            describe_validation_error(error)
            if isinstance(error, ValidationError)
            else str(error)
        )
        messages.append(f"Cannot read {location}: {reason}")
    return messages


def build_entry(*, harness: HarnessSetup, event: HookEvent) -> dict[str, object]:
    command = {"command": f"rulepack hook {event}"}
    matcher = {"matcher": harness.matcher} if event == "post-edit" else {}
    if event in harness.flat_events:
        return {**harness.flat_events[event], **command, **matcher}
    return {**matcher, "hooks": [{"type": "command", **command}]}


def add_hooks(
    *, harness: HarnessSetup, document: dict[str, object], events: list[HookEvent]
) -> dict[str, object]:
    """A copy of the document with each event's entry appended."""
    document = document or dict(harness.new_file_fields)
    key = HOOK_SET if harness.named_sets else "hooks"
    for event in events:
        table = HOOK_FILE.validate_python(document.get(key, {}))
        name = harness.events[event]
        entries = ENTRY_DICTS.validate_python(table.get(name, []))
        entry = build_entry(harness=harness, event=event)
        document = {**document, key: {**table, name: [*entries, entry]}}
    return document


def join_places(places: list[tuple[str, HookRegistration]]) -> str:
    return ", ".join(
        f"{location} under {registration.harness_event}"
        for location, registration in places
    )


def plan_addition(
    *,
    harness: HarnessSetup,
    hook_file: HookFile,
    location: str,
    events: list[HookEvent],
) -> SettingsChange:
    """The change that registers the events in the file."""
    document = add_hooks(harness=harness, document=hook_file.document, events=events)
    return SettingsChange(
        path=hook_file.path,
        location=location,
        before=hook_file.text,
        after=render_settings(document=document, like=hook_file.text),
        commands=[f"`rulepack hook {event}`" for event in events],
    )


def plan_install(
    *,
    harness: HarnessSetup,
    user_scope: bool,
    directory: Path,
    home: Path,
    ports: HookSetupPorts,
) -> SettingsPlan | BlockedPlan:
    """What installing would change in the project's or the user's settings."""
    scopes = read_scopes(
        harness=harness,
        user_scope=user_scope,
        directory=directory,
        home=home,
        ports=ports,
    )
    project, chosen = scopes.project, scopes.chosen
    places = collect_places(
        harness=harness, hook_files=chosen, project=project, home=home
    )
    missing = [event for event, found in places.items() if not found]
    location = format_hook_location(path=chosen[0].path, project=project, home=home)
    present = [
        f"`rulepack hook {event}` is already registered in "
        + join_places(found)
        + ". Left as it is; check it with `rulepack hook doctor`."
        for event, found in places.items()
        if found
    ]
    warnings = describe_duplicates(
        harness=harness, hook_files=scopes.other, project=project, home=home
    )
    manual_entry = (
        render_settings(
            document=add_hooks(harness=harness, document={}, events=missing), like=""
        )
        if missing
        else ""
    )
    if scopes.errors:
        return BlockedPlan(
            locations=[location],
            notes=present,
            warnings=warnings,
            error="\n".join(scopes.errors),
            manual_entry=manual_entry,
        )
    return SettingsPlan(
        locations=[location],
        changes=[
            plan_addition(
                harness=harness,
                hook_file=next(file for file in chosen if isinstance(file, HookFile)),
                location=location,
                events=missing,
            )
        ]
        if missing
        else [],
        notes=present,
        warnings=warnings,
        manual_entry=manual_entry,
    )


def describe_duplicates(
    *, harness: HarnessSetup, hook_files: list[HookFileRead], project: Path, home: Path
) -> list[str]:
    """Install warnings about the scope that is not being changed."""
    places = collect_places(
        harness=harness, hook_files=hook_files, project=project, home=home
    )
    return [
        *describe_errors(hook_files=hook_files, project=project, home=home),
        *(
            f"`rulepack hook {event}` is also registered in "
            + join_places(found)
            + f", so {harness.name} may run it more than once."
            for event, found in places.items()
            if found
        ),
    ]


def is_removable(command: str | None) -> bool:
    return (
        command is not None
        and parse_rulepack_command(command) is not None
        and not chains_commands(command)
    )


def strip_entry(entry: dict[str, object]) -> list[dict[str, object]]:
    """The entry without rulepack hooks, or nothing when it held only those."""
    parsed = ParsedEntry.model_validate(entry).to_hook_entry()
    if isinstance(parsed, FlatHandler):
        return [] if is_removable(parsed.shell_command) else [entry]
    handlers = ENTRY_DICTS.validate_python(entry["hooks"])
    kept = [
        handler
        for handler, model in zip(handlers, parsed.hooks, strict=True)
        if not is_removable(model.shell_command)
    ]
    if len(kept) == len(handlers):
        return [entry]
    return [{**entry, "hooks": kept}] if kept else []


def strip_table(table: dict[str, object]) -> dict[str, object]:
    """The event table without rulepack hooks and the events that leaves empty."""
    stripped: dict[str, object] = {}
    for event, value in table.items():
        entries = ENTRY_DICTS.validate_python(value)
        kept = [item for entry in entries for item in strip_entry(entry)]
        if kept or not entries:
            stripped[event] = kept
    return stripped


def remove_hooks(
    *, harness: HarnessSetup, document: dict[str, object]
) -> dict[str, object]:
    """A copy of the document without rulepack hooks."""
    stripped = dict(document)
    for key, value in select_tables(harness=harness, document=document).items():
        table = HOOK_FILE.validate_python(value)
        kept = strip_table(table)
        if kept or not table:
            stripped[key] = kept
        else:
            del stripped[key]
    return stripped


def describe_kept(
    *, hook_files: list[HookFile], project: Path, home: Path
) -> list[str]:
    """Notes on the rulepack hooks that uninstall leaves in place."""
    return [
        f"`{registration.command}` in"
        f" {format_hook_location(path=hook_file.path, project=project, home=home)}"
        f" under {registration.harness_event} also runs another command."
        " Left as it is; remove the rulepack part by hand."
        for hook_file in hook_files
        for registration in hook_file.registrations
        if not is_removable(registration.command)
    ]


def plan_removals(
    *, hook_files: list[HookFile], project: Path, home: Path
) -> list[SettingsChange]:
    """The change each file with removable hooks needs."""
    changes: list[SettingsChange] = []
    for hook_file in hook_files:
        removed = [
            f"`{registration.command}`"
            for registration in hook_file.registrations
            if is_removable(registration.command)
        ]
        if not removed:
            continue
        document = remove_hooks(harness=hook_file.harness, document=hook_file.document)
        changes.append(
            SettingsChange(
                path=hook_file.path,
                location=format_hook_location(
                    path=hook_file.path, project=project, home=home
                ),
                before=hook_file.text,
                after=render_settings(document=document, like=hook_file.text),
                commands=removed,
            )
        )
    return changes


def describe_remaining(
    *, harness: HarnessSetup, hook_files: list[HookFileRead], project: Path, home: Path
) -> list[str]:
    """Uninstall warnings about the scope that is not being changed."""
    return [
        *describe_errors(hook_files=hook_files, project=project, home=home),
        *(
            f"`{registration.command}` is still registered in"
            f" {format_hook_location(path=hook_file.path, project=project, home=home)}"
            " under"
            f" {registration.harness_event}, so {harness.name} still runs it."
            for hook_file in hook_files
            if isinstance(hook_file, HookFile)
            for registration in hook_file.registrations
        ),
    ]


def plan_uninstall(
    *,
    harness: HarnessSetup,
    user_scope: bool,
    directory: Path,
    home: Path,
    ports: HookSetupPorts,
) -> SettingsPlan | BlockedPlan:
    """What uninstalling would change in the project's or the user's settings."""
    scopes = read_scopes(
        harness=harness,
        user_scope=user_scope,
        directory=directory,
        home=home,
        ports=ports,
    )
    project, chosen = scopes.project, scopes.chosen
    locations = [
        format_hook_location(path=hook_file.path, project=project, home=home)
        for hook_file in chosen
    ]
    warnings = describe_remaining(
        harness=harness, hook_files=scopes.other, project=project, home=home
    )
    if scopes.errors:
        return BlockedPlan(
            locations=locations,
            notes=[],
            warnings=warnings,
            error="\n".join(scopes.errors),
        )
    readable = [hook_file for hook_file in chosen if isinstance(hook_file, HookFile)]
    return SettingsPlan(
        locations=locations,
        changes=plan_removals(hook_files=readable, project=project, home=home),
        notes=describe_kept(hook_files=readable, project=project, home=home),
        warnings=warnings,
    )
