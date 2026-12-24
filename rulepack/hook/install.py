from pathlib import Path

from pydantic import Field, TypeAdapter, ValidationError

from rulepack.utils import StrictModel, describe_validation_error, find_git_root

from .discovery import HOOK_FILE
from .doctor import format_hook_location
from .harnesses import HarnessSetup
from .settings_file import SettingsFile, read_settings_file, render_settings

HOOK_SET = "rulepack"
ENTRIES = TypeAdapter(list[object])


class InstallPlan(StrictModel):
    path: Path = Field(description="Settings file to change.")
    location: str = Field(description="The path as shown to the user.")
    before: str = Field(description="Current content, empty when missing.")
    after: str = Field(description="Content with the missing hooks added.")
    added: list[str] = Field(description="Hook commands the change registers.")
    present: list[str] = Field(description="Notes on hooks already registered.")
    warnings: list[str] = Field(description="Problems that do not stop the install.")
    error: str | None = Field(description="Why the file must not be changed.")
    manual_entry: str = Field(description="JSON to add by hand, empty when none.")


def build_entry(*, harness: HarnessSetup, event: str) -> dict[str, object]:
    command = {"command": f"rulepack hook {event}"}
    matcher = {"matcher": harness.matcher} if event == "post-edit" else {}
    if event in harness.flat_events:
        return {**harness.flat_events[event], **command, **matcher}
    return {**matcher, "hooks": [{"type": "command", **command}]}


def add_hooks(
    *, harness: HarnessSetup, document: dict[str, object], events: list[str]
) -> dict[str, object]:
    """A copy of the document with each event's entry appended."""
    document = document or dict(harness.new_file_fields)
    key = HOOK_SET if harness.named_sets else "hooks"
    for event in events:
        table = HOOK_FILE.validate_python(document.get(key, {}))
        name = harness.events[event]
        entries = ENTRIES.validate_python(table.get(name, []))
        entry = build_entry(harness=harness, event=event)
        document = {**document, key: {**table, name: [*entries, entry]}}
    return document


class ScopeHooks(StrictModel):
    files: dict[Path, SettingsFile] = Field(description="The files that could be read.")
    places: dict[str, list[str]] = Field(
        description="Where each hook event is registered."
    )
    errors: list[str] = Field(description="Why the other files could not be read.")


def read_scope(
    *, harness: HarnessSetup, paths: list[Path], project: Path, home: Path
) -> ScopeHooks:
    files: dict[Path, SettingsFile] = {}
    places: dict[str, list[str]] = {event: [] for event in harness.events}
    errors: list[str] = []
    for path in paths:
        location = format_hook_location(path=path, project=project, home=home)
        try:
            files[path] = read_settings_file(harness=harness, path=path)
        except (OSError, ValueError) as error:
            reason = (
                describe_validation_error(error)
                if isinstance(error, ValidationError)
                else error
            )
            errors.append(f"Cannot read {location}: {reason}")
            continue
        for registration in files[path].registrations:
            if registration.rulepack.event in places:
                places[registration.rulepack.event].append(
                    f"{location} under {registration.harness_event}"
                )
    return ScopeHooks(files=files, places=places, errors=errors)


def split_scope_paths(
    *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
) -> tuple[list[Path], list[Path]]:
    """The files of the chosen scope, then those only the other scope reaches."""
    project_paths = [project / name for name in harness.project_files]
    user_paths = [home / name for name in harness.user_files]
    paths, others = (
        (user_paths, project_paths) if user_scope else (project_paths, user_paths)
    )
    # A project that is the home directory reaches the same files in both scopes.
    resolved = {path.resolve() for path in paths}
    return paths, [path for path in others if path.resolve() not in resolved]


def describe_present(places: dict[str, list[str]]) -> list[str]:
    return [
        f"`rulepack hook {event}` is already registered in {', '.join(found)}."
        " Left as it is; check it with `rulepack hook doctor`."
        for event, found in places.items()
        if found
    ]


def describe_duplicates(*, harness: HarnessSetup, other: ScopeHooks) -> list[str]:
    """Warnings about the scope that is not being changed."""
    return [
        *other.errors,
        *(
            f"`rulepack hook {event}` is also registered in {', '.join(found)},"
            f" so {harness.name} may run it more than once."
            for event, found in other.places.items()
            if found
        ),
    ]


def plan_install(
    *, harness: HarnessSetup, user_scope: bool, directory: Path, home: Path
) -> InstallPlan:
    """What installing would change in the project's or the user's settings."""
    project = find_git_root(directory) or directory
    paths, others = split_scope_paths(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    scope = read_scope(harness=harness, paths=paths, project=project, home=home)
    other = read_scope(harness=harness, paths=others, project=project, home=home)
    missing = [event for event, found in scope.places.items() if not found]
    target = paths[0]
    before = scope.files[target].text if target in scope.files else ""
    after = before
    if missing and not scope.errors:
        document = add_hooks(
            harness=harness, document=scope.files[target].document, events=missing
        )
        after = render_settings(document=document, like=before)
    manual = add_hooks(harness=harness, document={}, events=missing)
    return InstallPlan(
        path=target,
        location=format_hook_location(path=target, project=project, home=home),
        before=before,
        after=after,
        added=[f"`rulepack hook {event}`" for event in missing],
        present=describe_present(scope.places),
        warnings=describe_duplicates(harness=harness, other=other),
        error="\n".join(scope.errors) or None,
        manual_entry=render_settings(document=manual, like="") if missing else "",
    )
