import contextlib
import re
import shlex
from codecs import BOM_UTF8
from pathlib import Path

from pydantic import BaseModel, Field, InstanceOf, TypeAdapter

from rulepack.core.shared import StrictModel, format_relative_posix

from .events import HookEvent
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


class FlatHandler(HookHandler):
    """A handler registered directly under its event, with its own command."""

    matcher: str | None = Field(description="Tool matcher, None to match every tool.")

    def list_commands(self) -> list[str]:
        return [command] if (command := self.shell_command) else []


class MatcherGroup(BaseModel):
    """A matcher with nested handlers, which alone run commands."""

    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    hooks: list[HookHandler] = Field(description="Handlers the matcher runs.")

    def list_commands(self) -> list[str]:
        return [command for hook in self.hooks if (command := hook.shell_command)]


HookEntry = FlatHandler | MatcherGroup


class ParsedEntry(HookHandler):
    """An event entry as the hook file writes it."""

    matcher: str | None = Field(
        default=None, description="Tool matcher, None to match every tool."
    )
    hooks: list[HookHandler] | None = Field(
        default=None,
        description="Nested handlers; None when the entry is itself a handler.",
    )

    def to_hook_entry(self) -> HookEntry:
        if self.hooks is None:
            return FlatHandler(
                type=self.type, command=self.command, matcher=self.matcher
            )
        return MatcherGroup(matcher=self.matcher, hooks=self.hooks)


HOOK_SET = "rulepack"
HOOK_FILE = TypeAdapter(dict[str, object])
EVENT_TABLE = TypeAdapter(dict[str, list[ParsedEntry]])


# A word made only of these ends one command of a chain.
SEPARATORS = ";&|\n"
# A leading `NAME=value` word, which sets a variable and starts no program.
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")


class RulepackCommand(StrictModel):
    executable: str = Field(
        description="Program the shell starts to run rulepack, never run."
    )
    event: str = Field(description="Word after `rulepack hook`, empty when missing.")


def split_commands(command: str) -> list[list[str]]:
    """The words of each chained command, without their surrounding quotes."""
    # A trailing backslash continues the command on the next line.
    joined = command.replace("\\\n", " ")
    lexer = shlex.shlex(joined, posix=False, punctuation_chars=SEPARATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        words = list(lexer)
    except ValueError:
        return [joined.split()]
    commands: list[list[str]] = [[]]
    for word in words:
        if word.strip(SEPARATORS):
            commands[-1].append(word.strip("\"'"))
        else:
            commands.append([])
    return commands


def parse_rulepack_command(command: str) -> RulepackCommand | None:
    """The executable and hook event of a `rulepack hook` command, else None."""
    for words in split_commands(command):
        for index, word in enumerate(words[:-1]):
            if Path(word).stem.lower() == "rulepack" and words[index + 1] == "hook":
                executable = next(
                    started for started in words if not ASSIGNMENT.match(started)
                )
                event = words[index + 2] if index + 2 < len(words) else ""
                return RulepackCommand(executable=executable, event=event)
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
    text: str = Field(description="File content, empty when missing.")
    document: dict[str, object] = Field(description="The parsed content.")
    registrations: list[HookRegistration] = Field(
        description="The rulepack hooks the file registers."
    )


class UnreadableHookFile(StrictModel):
    harness: HarnessSetup = Field(description="Harness that reads this file.")
    path: Path = Field(description="Location of the hook file.")
    error: InstanceOf[Exception] = Field(description="Why the file could not be read.")


HookFileRead = HookFile | UnreadableHookFile


def select_tables(
    *, harness: HarnessSetup, document: dict[str, object]
) -> dict[str, object]:
    """The document's event tables, each under the key that holds it."""
    if harness.named_sets:
        return {
            key: value
            for key, value in document.items()
            if isinstance(value, dict) or key == HOOK_SET
        }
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
        for entry in (parsed.to_hook_entry() for parsed in entries)
        for command in entry.list_commands()
        if (rulepack := parse_rulepack_command(command))
    ]


def read_hook_file(*, harness: HarnessSetup, path: Path) -> HookFileRead:
    """One hook file, empty when missing, or the reason it is not safe to use."""
    try:
        content = b""
        with contextlib.suppress(FileNotFoundError):
            content = path.read_bytes()
        json_bytes = content.removeprefix(BOM_UTF8)
        document = HOOK_FILE.validate_json(json_bytes) if json_bytes.strip() else {}
        return HookFile(
            harness=harness,
            path=path,
            text=content.decode("utf-8"),
            document=document,
            registrations=list_registrations(harness=harness, document=document),
        )
    except (OSError, ValueError) as error:
        return UnreadableHookFile(harness=harness, path=path, error=error)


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
    *, harness: HarnessSetup, hook_files: list[HookFileRead], project: Path, home: Path
) -> dict[HookEvent, list[tuple[str, HookRegistration]]]:
    """Each hook event's (file location, registration) pairs in the harness's files."""
    places: dict[HookEvent, list[tuple[str, HookRegistration]]] = {
        event: [] for event in harness.events
    }
    for hook_file in hook_files:
        if (
            isinstance(hook_file, UnreadableHookFile)
            or hook_file.harness.name != harness.name
        ):
            continue
        location = format_hook_location(path=hook_file.path, project=project, home=home)
        for registration in hook_file.registrations:
            if registration.rulepack.event in places:
                places[registration.rulepack.event].append((location, registration))
    return places


def discover_hook_files(*, project: Path, home: Path) -> list[HookFileRead]:
    """Every existing project and user hook file of each supported harness."""
    hook_files: list[HookFileRead] = []
    for harness in HARNESS_SETUPS:
        paths, others = split_scope_paths(
            harness=harness, user_scope=False, project=project, home=home
        )
        unique: dict[Path, Path] = {}
        for path in (*paths, *others):
            # Two names can reach one file, which is then read under the first.
            unique.setdefault(path.resolve(), path)
        hook_files.extend(
            read_hook_file(harness=harness, path=path)
            for path in unique.values()
            if path.is_file()
        )
    return hook_files
