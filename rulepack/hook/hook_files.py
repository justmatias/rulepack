import contextlib
import re
import shlex
from codecs import BOM_UTF8
from pathlib import Path
from typing import ClassVar, Self

from pydantic import BaseModel, Field, InstanceOf, TypeAdapter

from rulepack.utils import StrictModel, format_relative_posix

from .harnesses import HARNESS_SETUPS, HarnessSetup


class HookHandler(BaseModel):
    type: str = Field(default="command", description="Only command hooks run.")
    command: str | None = Field(
        default=None, description="Shell command; None when the handler has none."
    )

    @property
    def shell_command(self) -> str | None:
        """The command the harness runs, None when it runs none."""
        return (self.command or None) if self.type == "command" else None


class HookEntry(HookHandler):
    """A matcher group with nested handlers, or a handler with its own command."""

    matcher: str | None = Field(
        default=None, description="Tool matcher, None to match every tool."
    )
    hooks: list[HookHandler] | None = Field(
        default=None,
        description="Nested handlers; None when the entry is itself a handler.",
    )

    def list_commands(self) -> list[str]:
        handlers = self.hooks if self.hooks is not None else [self]
        return [command for handler in handlers if (command := handler.shell_command)]


HOOK_FILE = TypeAdapter(dict[str, object])
EVENT_TABLE = TypeAdapter(dict[str, list[HookEntry]])


# Quoted, escaped and redirection text, whose operators do not join two commands.
NOT_CHAINING = re.compile(r""""(?:\\.|[^"\\])*"|'[^']*'|\\.|&>|[<>]&|>\|""", re.DOTALL)
# Escapes are matched first, so an escaped `$(` or backtick is not captured.
QUOTED_SUBSTITUTION = re.compile(r"\\.|(\$\(|`)", re.DOTALL)
# Operators that join a command to another, or run one inside it.
CHAINING = re.compile(r"[;&|\n\r`]|\$\(")


def split_commands(command: str) -> list[str]:
    """The shell command cut at the operators that join or run other commands."""
    segments: list[str] = []
    start = 0

    def cut(begin: int, end: int) -> None:
        nonlocal start
        segments.append(command[start:begin])
        start = end

    position = 0
    for span in NOT_CHAINING.finditer(command):
        for operator in CHAINING.finditer(command, position, span.start()):
            cut(operator.start(), operator.end())
        if span[0].startswith('"'):
            # A double-quoted span still runs its command substitutions.
            for substitution in QUOTED_SUBSTITUTION.finditer(span[0]):
                if substitution[1]:
                    cut(
                        span.start() + substitution.start(1),
                        span.start() + substitution.end(1),
                    )
        position = span.end()
    for operator in CHAINING.finditer(command, position):
        cut(operator.start(), operator.end())
    segments.append(command[start:])
    return segments


def chains_commands(command: str) -> bool:
    """Whether the shell command runs more than one command."""
    return len(split_commands(command.strip())) > 1


class RulepackCommand(StrictModel):
    # A leading `NAME=value` word, which sets a variable and starts no program.
    ASSIGNMENT: ClassVar[re.Pattern[str]] = re.compile(r"[A-Za-z_]\w*=")

    executable: str = Field(
        description="Program the shell starts to run rulepack, never run."
    )
    event: str = Field(description="Word after `rulepack hook`, empty when missing.")

    @classmethod
    def parse(cls, command: str) -> Self | None:
        """The executable and hook event of a `rulepack hook` command, else None."""
        for segment in split_commands(command):
            try:
                words = [
                    word.strip("\"'") for word in shlex.split(segment, posix=False)
                ]
            except ValueError:
                words = segment.split()
            for index, word in enumerate(words[:-1]):
                program = Path(word.replace("\\", "/")).stem.lower()
                if program == "rulepack" and words[index + 1] == "hook":
                    executable = next(
                        started
                        for started in words
                        if not cls.ASSIGNMENT.match(started)
                    )
                    event = words[index + 2] if index + 2 < len(words) else ""
                    return cls(executable=executable, event=event)
        return None


class HookRegistration(StrictModel):
    harness_event: str = Field(description="Harness event that runs the command.")
    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    command: str = Field(description="Command as written in the hook file.")
    hook_set: str | None = Field(
        description="Named hook set holding it, None when the file has no sets."
    )
    rulepack: RulepackCommand = Field(description="The parsed rulepack command.")


class HookFile(StrictModel):
    harness: HarnessSetup = Field(description="Harness that reads this file.")
    path: Path = Field(description="Location of the hook file.")
    text: str = Field(default="", description="File content, empty when missing.")
    document: dict[str, object] = Field(
        default_factory=dict, description="The parsed content."
    )
    registrations: list[HookRegistration] = Field(
        default_factory=list, description="The rulepack hooks the file registers."
    )
    error: InstanceOf[Exception] | None = Field(
        default=None, description="Why the file could not be read."
    )

    @classmethod
    def read(cls, *, harness: HarnessSetup, path: Path) -> Self:
        """One hook file, empty when missing, or the reason it is not safe to use."""
        try:
            content = b""
            with contextlib.suppress(FileNotFoundError):
                content = path.read_bytes()
            json_bytes = content.removeprefix(BOM_UTF8)
            document = HOOK_FILE.validate_json(json_bytes) if json_bytes.strip() else {}
            return cls(
                harness=harness,
                path=path,
                text=content.decode("utf-8"),
                document=document,
                registrations=list_registrations(harness=harness, document=document),
            )
        except (OSError, ValueError) as error:
            return cls(harness=harness, path=path, error=error)


def select_tables(
    *, harness: HarnessSetup, document: dict[str, object]
) -> dict[str, object]:
    """The document's event tables, each under the key that holds it."""
    if harness.named_sets:
        return document
    return {"hooks": document["hooks"]} if "hooks" in document else {}


def list_registrations(
    *, harness: HarnessSetup, document: dict[str, object]
) -> list[HookRegistration]:
    """The rulepack hooks in a parsed hook file; raises ValueError on a bad shape."""
    return [
        HookRegistration(
            harness_event=event,
            matcher=entry.matcher,
            command=command,
            hook_set=key if harness.named_sets else None,
            rulepack=rulepack,
        )
        for key, table in select_tables(harness=harness, document=document).items()
        for event, entries in EVENT_TABLE.validate_python(table).items()
        for entry in entries
        for command in entry.list_commands()
        if (rulepack := RulepackCommand.parse(command))
    ]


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


def format_hook_location(*, path: Path, project: Path, home: Path) -> str:
    if path.is_relative_to(project):
        return format_relative_posix(path=path, root=project)
    return f"~/{path.relative_to(home).as_posix()}"


def collect_places(
    *, harness: HarnessSetup, hook_files: list[HookFile], project: Path, home: Path
) -> dict[str, list[tuple[str, HookRegistration]]]:
    """Each hook event's (file location, registration) pairs in the harness's files."""
    places: dict[str, list[tuple[str, HookRegistration]]] = {
        event: [] for event in harness.events
    }
    for hook_file in hook_files:
        if hook_file.harness.name != harness.name:
            continue
        location = format_hook_location(path=hook_file.path, project=project, home=home)
        for registration in hook_file.registrations:
            if registration.rulepack.event in places:
                places[registration.rulepack.event].append((location, registration))
    return places


def discover_hook_files(*, project: Path, home: Path) -> list[HookFile]:
    """Every existing project and user hook file of each supported harness."""
    hook_files: list[HookFile] = []
    for harness in HARNESS_SETUPS:
        paths, others = split_scope_paths(
            harness=harness, user_scope=False, project=project, home=home
        )
        unique: dict[Path, Path] = {}
        for path in (*paths, *others):
            # Two names can reach one file, which is then read under the first.
            unique.setdefault(path.resolve(), path)
        hook_files.extend(
            HookFile.read(harness=harness, path=path)
            for path in unique.values()
            if path.is_file()
        )
    return hook_files
