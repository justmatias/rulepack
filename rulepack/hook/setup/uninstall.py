from pathlib import Path

from pydantic import Field, TypeAdapter

from rulepack.hook.harnesses import HarnessSetup
from rulepack.utils import StrictModel

from .discovery import (
    HOOK_FILE,
    HookEntry,
    chains_commands,
    format_hook_location,
    parse_rulepack_command,
)
from .settings_file import (
    ScopeHooks,
    SettingsChange,
    read_scopes,
    render_settings,
)

ENTRY_DICTS = TypeAdapter(list[dict[str, object]])


class HookRemoval(SettingsChange):
    removed: list[str] = Field(description="Hook commands the change removes.")


class Removals(StrictModel):
    changes: list[HookRemoval] = Field(description="One change per file to rewrite.")
    kept: list[str] = Field(description="Notes on hooks that must be removed by hand.")


class UninstallPlan(StrictModel):
    locations: list[str] = Field(description="The files of the chosen scope.")
    changes: list[HookRemoval] = Field(description="One change per file to rewrite.")
    kept: list[str] = Field(description="Notes on hooks that must be removed by hand.")
    warnings: list[str] = Field(description="Problems that do not stop the uninstall.")
    error: str | None = Field(description="Why no file must be changed.")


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
    stripped: dict[str, object] = {}
    for key, value in document.items():
        if not harness.named_sets and key != "hooks":
            stripped[key] = value
            continue
        table = HOOK_FILE.validate_python(value)
        kept = strip_table(table)
        if kept or not table:
            stripped[key] = kept
    return stripped


def plan_removals(
    *, harness: HarnessSetup, scope: ScopeHooks, project: Path, home: Path
) -> Removals:
    """The change each file needs, and notes on the hooks left in place."""
    changes: list[HookRemoval] = []
    kept: list[str] = []
    for path, settings in scope.files.items():
        location = format_hook_location(path=path, project=project, home=home)
        removed: list[str] = []
        for registration in settings.registrations:
            if is_removable(registration.command):
                removed.append(f"`{registration.command}`")
            else:
                kept.append(
                    f"`{registration.command}` in {location} under"
                    f" {registration.harness_event} also runs another command."
                    " Left as it is; remove the rulepack part by hand."
                )
        if not removed:
            continue
        document = remove_hooks(harness=harness, document=settings.document)
        changes.append(
            HookRemoval(
                path=path,
                location=location,
                before=settings.text,
                after=render_settings(document=document, like=settings.text),
                removed=removed,
            )
        )
    return Removals(changes=changes, kept=kept)


def describe_remaining(
    *, harness: HarnessSetup, other: ScopeHooks, project: Path, home: Path
) -> list[str]:
    """Warnings about the scope that is not being changed."""
    return [
        *other.errors,
        *(
            f"`{registration.command}` is still registered in"
            f" {format_hook_location(path=path, project=project, home=home)} under"
            f" {registration.harness_event}, so {harness.name} still runs it."
            for path, settings in other.files.items()
            for registration in settings.registrations
        ),
    ]


def plan_uninstall(
    *, harness: HarnessSetup, user_scope: bool, directory: Path, home: Path
) -> UninstallPlan:
    """What uninstalling would change in the project's or the user's settings."""
    scopes = read_scopes(
        harness=harness, user_scope=user_scope, directory=directory, home=home
    )
    scope, project = scopes.chosen, scopes.project
    removals = (
        Removals(changes=[], kept=[])
        if scope.errors
        else plan_removals(harness=harness, scope=scope, project=project, home=home)
    )
    return UninstallPlan(
        locations=[
            format_hook_location(path=path, project=project, home=home)
            for path in scopes.paths
        ],
        changes=removals.changes,
        kept=removals.kept,
        warnings=describe_remaining(
            harness=harness, other=scopes.other, project=project, home=home
        ),
        error="\n".join(scope.errors) or None,
    )
