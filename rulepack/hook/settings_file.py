import json
import re
from pathlib import Path
from typing import Self

from pydantic import Field, ValidationError

from rulepack.utils import (
    StrictModel,
    describe_validation_error,
    find_git_root,
    write_text_atomically,
)

from .discovery import (
    HookRegistration,
    format_hook_location,
    list_registrations,
    parse_hook_document,
)
from .harnesses import HarnessSetup


class SettingsFile(StrictModel):
    text: str = Field(description="File content, empty when the file is missing.")
    document: dict[str, object] = Field(description="The parsed content.")
    registrations: list[HookRegistration] = Field(
        description="The rulepack hooks the file registers."
    )

    @classmethod
    def read(cls, *, harness: HarnessSetup, path: Path) -> Self:
        """Raises OSError or ValueError for a file that is not safe to rewrite."""
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            content = b""
        document = parse_hook_document(content)
        return cls(
            text=content.decode("utf-8"),
            document=document,
            registrations=list_registrations(harness=harness, document=document),
        )


class ScopeHooks(StrictModel):
    files: dict[Path, SettingsFile] = Field(description="The files that could be read.")
    places: dict[str, list[str]] = Field(
        description="Where each hook event is registered."
    )
    errors: list[str] = Field(description="Why the other files could not be read.")


class Scopes(StrictModel):
    project: Path = Field(description="Project root that names the shown paths.")
    paths: list[Path] = Field(description="The files of the chosen scope.")
    chosen: ScopeHooks = Field(description="What those files hold.")
    other: ScopeHooks = Field(description="What only the other scope's files hold.")


class SettingsChange(StrictModel):
    path: Path = Field(description="Settings file to change.")
    location: str = Field(description="The path as shown to the user.")
    before: str = Field(description="Current content, empty when missing.")
    after: str = Field(description="Content after the change.")


def read_scope(
    *, harness: HarnessSetup, paths: list[Path], project: Path, home: Path
) -> ScopeHooks:
    files: dict[Path, SettingsFile] = {}
    places: dict[str, list[str]] = {event: [] for event in harness.events}
    errors: list[str] = []
    for path in paths:
        location = format_hook_location(path=path, project=project, home=home)
        try:
            files[path] = SettingsFile.read(harness=harness, path=path)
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


def read_scopes(
    *, harness: HarnessSetup, user_scope: bool, directory: Path, home: Path
) -> Scopes:
    project = find_git_root(directory) or directory
    paths, others = split_scope_paths(
        harness=harness, user_scope=user_scope, project=project, home=home
    )
    chosen = read_scope(harness=harness, paths=paths, project=project, home=home)
    other = read_scope(harness=harness, paths=others, project=project, home=home)
    return Scopes(project=project, paths=paths, chosen=chosen, other=other)


def render_settings(*, document: dict[str, object], like: str) -> str:
    """JSON with the indentation, line endings and final newline of `like`."""
    indented = re.search(r"^[ \t]+(?=\S)", like, re.MULTILINE)
    indent = indented.group() if indented else 2
    text = json.dumps(document, indent=indent, ensure_ascii=False)
    if not like.strip() or like.endswith("\n"):
        text += "\n"
    return text.replace("\n", "\r\n") if "\r\n" in like else text


def write_settings_file(*, path: Path, text: str) -> None:
    # A symlinked settings file, as in dotfiles setups, keeps its link.
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path=target, text=text)
