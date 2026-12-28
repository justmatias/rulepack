import re
import shlex
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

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


class RulepackCommand(StrictModel):
    executable: str = Field(description="First word of the command, never run.")
    event: str = Field(description="Word after `rulepack hook`, empty when missing.")


def parse_rulepack_command(command: str) -> RulepackCommand | None:
    """The executable and hook event of a `rulepack hook` command, else None."""
    try:
        words = [word.strip("\"'") for word in shlex.split(command, posix=False)]
    except ValueError:
        words = command.split()
    for index, word in enumerate(words[:-1]):
        if Path(word).stem.lower() == "rulepack" and words[index + 1] == "hook":
            event = words[index + 2] if index + 2 < len(words) else ""
            return RulepackCommand(executable=words[0], event=event)
    return None


# Quoted, escaped and redirection text, whose operators do not join two commands.
NOT_CHAINING = re.compile(r""""(?:\\.|[^"\\])*"|'[^']*'|\\.|&>|[<>]&|>\|""", re.DOTALL)
# Escapes are matched first, so an escaped `$(` or backtick is not captured.
QUOTED_SUBSTITUTION = re.compile(r"\\.|(\$\(|`)", re.DOTALL)
CHAINING = re.compile(r"[;&|\n\r`]|\$\(")


def keep_substitutions(span: re.Match[str]) -> str:
    """The command substitutions the shell still runs inside a double-quoted span."""
    if not span[0].startswith('"'):
        return ""
    return "".join(QUOTED_SUBSTITUTION.findall(span[0]))


def chains_commands(command: str) -> bool:
    """Whether the shell command runs more than one command."""
    unquoted = NOT_CHAINING.sub(keep_substitutions, command.strip())
    return CHAINING.search(unquoted) is not None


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
    registrations: list[HookRegistration] = Field(
        default_factory=list, description="The rulepack hooks the file registers."
    )
    error: str | None = Field(
        default=None, description="Why the file could not be read."
    )


def parse_hook_document(content: bytes) -> dict[str, object]:
    """The parsed hook file, empty when it holds only whitespace."""
    return HOOK_FILE.validate_json(content) if content.strip() else {}


def list_registrations(
    *, harness: HarnessSetup, document: dict[str, object]
) -> list[HookRegistration]:
    """The rulepack hooks in a parsed hook file; raises ValueError on a bad shape."""
    tables = document if harness.named_sets else {None: document.get("hooks", {})}
    return [
        HookRegistration(
            harness_event=event,
            matcher=entry.matcher,
            command=command,
            hook_set=hook_set,
            rulepack=rulepack,
        )
        for hook_set, table in tables.items()
        for event, entries in EVENT_TABLE.validate_python(table).items()
        for entry in entries
        for command in entry.list_commands()
        if (rulepack := parse_rulepack_command(command))
    ]


def read_hook_file(*, harness: HarnessSetup, path: Path) -> HookFile:
    """The rulepack registrations in one hook file, ignoring other commands."""
    try:
        document = parse_hook_document(path.read_bytes())
        registrations = list_registrations(harness=harness, document=document)
    except (OSError, ValueError) as error:
        return HookFile(harness=harness, path=path, error=str(error))
    return HookFile(harness=harness, path=path, registrations=registrations)


def list_hook_paths(*, harness: HarnessSetup, project: Path, home: Path) -> list[Path]:
    """The harness's hook paths, each file once under its first spelling."""
    paths: dict[Path, Path] = {}
    for path in (
        *(project / name for name in harness.project_files),
        *(home / name for name in harness.user_files),
    ):
        # A project that is the home directory reaches some files twice.
        paths.setdefault(path.resolve(), path)
    return list(paths.values())


def format_hook_location(*, path: Path, project: Path, home: Path) -> str:
    if path.is_relative_to(project):
        return format_relative_posix(path=path, root=project)
    return f"~/{path.relative_to(home).as_posix()}"


def discover_hook_files(*, project: Path, home: Path) -> list[HookFile]:
    """Every existing project and user hook file of each supported harness."""
    return [
        read_hook_file(harness=harness, path=path)
        for harness in HARNESS_SETUPS
        for path in list_hook_paths(harness=harness, project=project, home=home)
        if path.is_file()
    ]
