import json
import re
from pathlib import Path

from pydantic import Field, TypeAdapter, ValidationError

from rulepack.utils import (
    StrictModel,
    describe_validation_error,
    find_git_root,
    write_text_atomically,
)

from .events import HookEvent
from .harnesses import HarnessSetup
from .hook_files import (
    HOOK_FILE,
    HOOK_SET,
    HookEntry,
    HookFile,
    HookRegistration,
    chains_commands,
    collect_places,
    format_hook_location,
    parse_rulepack_command,
    read_hook_file,
    select_tables,
    split_scope_paths,
)

ENTRY_DICTS = TypeAdapter(list[dict[str, object]])


class SettingsChange(StrictModel):
    path: Path = Field(description="Settings file to change.")
    location: str = Field(description="The path as shown to the user.")
    before: str = Field(description="Current content, empty when missing.")
    after: str = Field(description="Content after the change.")
    commands: list[str] = Field(description="Hook commands the change adds or removes.")


class SettingsPlan(StrictModel):
    locations: list[str] = Field(description="The files the plan may change.")
    changes: list[SettingsChange] = Field(description="One change per file to rewrite.")
    notes: list[str] = Field(description="Notes on hooks the plan leaves as they are.")
    warnings: list[str] = Field(description="Problems that do not stop the change.")
    error: str | None = Field(description="Why no file must be changed.")
    manual_entry: str = Field(
        default="", description="JSON to add by hand, empty when none."
    )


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


def write_settings_file(*, path: Path, text: str) -> None:
    # A symlinked settings file, as in dotfiles setups, keeps its link.
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path=target, text=text)


def read_scopes(
    *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
) -> tuple[list[HookFile], list[HookFile]]:
    """The hook files of the chosen scope, then those of the other scope."""
    paths, others = split_scope_paths(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    return (
        [read_hook_file(harness=harness, path=path) for path in paths],
        [read_hook_file(harness=harness, path=path) for path in others],
    )


def describe_errors(
    *, hook_files: list[HookFile], project: Path, home: Path
) -> list[str]:
    """Why each unreadable file could not be read."""
    messages: list[str] = []
    for hook_file in hook_files:
        error = hook_file.error
        if error is None:
            continue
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


def plan_install(
    *, harness: HarnessSetup, user_scope: bool, directory: Path, home: Path
) -> SettingsPlan:
    """What installing would change in the project's or the user's settings."""
    project = find_git_root(directory) or directory
    chosen, other = read_scopes(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    errors = describe_errors(hook_files=chosen, project=project, home=home)
    places = collect_places(
        harness=harness, hook_files=chosen, project=project, home=home
    )
    missing = [event for event, found in places.items() if not found]
    target = chosen[0]
    location = format_hook_location(path=target.path, project=project, home=home)
    changes: list[SettingsChange] = []
    if missing and not errors:
        document = add_hooks(harness=harness, document=target.document, events=missing)
        changes.append(
            SettingsChange(
                path=target.path,
                location=location,
                before=target.text,
                after=render_settings(document=document, like=target.text),
                commands=[f"`rulepack hook {event}`" for event in missing],
            )
        )
    present = [
        f"`rulepack hook {event}` is already registered in "
        + join_places(found)
        + ". Left as it is; check it with `rulepack hook doctor`."
        for event, found in places.items()
        if found
    ]
    return SettingsPlan(
        locations=[location],
        changes=changes,
        notes=present,
        warnings=describe_duplicates(
            harness=harness, hook_files=other, project=project, home=home
        ),
        error="\n".join(errors) or None,
        manual_entry=render_settings(
            document=add_hooks(harness=harness, document={}, events=missing), like=""
        )
        if missing
        else "",
    )


def describe_duplicates(
    *, harness: HarnessSetup, hook_files: list[HookFile], project: Path, home: Path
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
    parsed = HookEntry.model_validate(entry)
    if parsed.hooks is None:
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
    *, harness: HarnessSetup, hook_files: list[HookFile], project: Path, home: Path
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
            for registration in hook_file.registrations
        ),
    ]


def plan_uninstall(
    *, harness: HarnessSetup, user_scope: bool, directory: Path, home: Path
) -> SettingsPlan:
    """What uninstalling would change in the project's or the user's settings."""
    project = find_git_root(directory) or directory
    chosen, other = read_scopes(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    errors = describe_errors(hook_files=chosen, project=project, home=home)
    removable = [] if errors else chosen
    return SettingsPlan(
        locations=[
            format_hook_location(path=hook_file.path, project=project, home=home)
            for hook_file in chosen
        ],
        changes=plan_removals(hook_files=removable, project=project, home=home),
        notes=describe_kept(hook_files=removable, project=project, home=home),
        warnings=describe_remaining(
            harness=harness, hook_files=other, project=project, home=home
        ),
        error="\n".join(errors) or None,
    )
