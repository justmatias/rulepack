import shlex
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter


class HarnessSetup(BaseModel):
    """Where one agent harness keeps its hooks and how rulepack registers in them."""

    name: str = Field(description="Harness name shown to the user.")
    project_files: tuple[str, ...] = Field(
        description="Hook files relative to the project root."
    )
    user_files: tuple[str, ...] = Field(
        description="Hook files relative to the home directory."
    )
    events: dict[str, str] = Field(
        description="Harness event that should run each rulepack hook event."
    )
    edit_tools: tuple[str, ...] = Field(
        description="Tool names the post-edit matcher must select."
    )
    matcher: str = Field(description="Documented post-edit matcher.")
    named_sets: bool = Field(
        default=False,
        description="Whether the file maps hook set names to event tables.",
    )
    manual_check: str = Field(
        description="A step that static configuration cannot verify."
    )


HARNESS_SETUPS = (
    HarnessSetup(
        name="Claude Code",
        project_files=(".claude/settings.json", ".claude/settings.local.json"),
        user_files=(".claude/settings.json",),
        events={"post-edit": "PostToolUse", "stop": "Stop"},
        edit_tools=("Edit", "Write"),
        matcher="Edit|MultiEdit|Write",
        manual_check=(
            "Claude Code reads hooks when a session starts. After changing them,"
            " restart the session or review them with /hooks."
        ),
    ),
    HarnessSetup(
        name="Codex",
        project_files=(".codex/hooks.json",),
        user_files=(".codex/hooks.json",),
        events={"post-edit": "PostToolUse", "stop": "Stop"},
        edit_tools=("apply_patch",),
        matcher="apply_patch",
        manual_check=(
            "Codex runs a project's hooks only after you trust them."
            " Review them with /hooks."
        ),
    ),
    HarnessSetup(
        name="Cursor",
        project_files=(".cursor/hooks.json",),
        user_files=(".cursor/hooks.json",),
        events={"post-edit": "postToolUse", "stop": "stop"},
        edit_tools=("Write", "StrReplace"),
        matcher="Write|StrReplace|search_replace",
        manual_check=(
            "Cursor shows findings only through postToolUse additional_context and"
            " the stop followup_message. Confirm that both reach the agent in a"
            " session."
        ),
    ),
    HarnessSetup(
        name="Antigravity",
        project_files=(".agents/hooks.json",),
        user_files=(".gemini/config/hooks.json",),
        events={"post-edit": "PostToolUse", "stop": "Stop"},
        edit_tools=("write_file", "edit_file"),
        matcher="^(write_file|edit_file)$",
        named_sets=True,
        manual_check=(
            "Antigravity applies post-edit findings with overwriteResult, which"
            " needs App 2.38.0 or CLI 1.5.22 or later."
        ),
    ),
)


class HookHandler(BaseModel):
    type: str = Field(default="command", description="Only command hooks run.")
    command: str | None = None


class HookEntry(HookHandler):
    """A matcher group with nested handlers, or a handler with its own command."""

    matcher: str | None = None
    hooks: list[HookHandler] | None = None

    def list_commands(self) -> list[str]:
        handlers = self.hooks if self.hooks is not None else [self]
        return [
            handler.command
            for handler in handlers
            if handler.type == "command" and handler.command
        ]


HOOK_FILE = TypeAdapter(dict[str, object])
EVENT_TABLE = TypeAdapter(dict[str, list[HookEntry]])


class RulepackCommand(BaseModel):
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


class HookRegistration(BaseModel):
    harness_event: str = Field(description="Harness event that runs the command.")
    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    command: str = Field(description="Command as written in the hook file.")
    rulepack: RulepackCommand = Field(description="The parsed rulepack command.")


class HookFile(BaseModel):
    harness: HarnessSetup = Field(description="Harness that reads this file.")
    path: Path = Field(description="Location of the hook file.")
    registrations: list[HookRegistration] = Field(
        default_factory=list, description="The rulepack hooks the file registers."
    )
    error: str | None = Field(
        default=None, description="Why the file could not be read."
    )


def read_hook_file(*, harness: HarnessSetup, path: Path) -> HookFile:
    """The rulepack registrations in one hook file, ignoring other commands."""
    try:
        document = HOOK_FILE.validate_json(path.read_bytes())
        tables = (
            list(document.values())
            if harness.named_sets
            else [document.get("hooks", {})]
        )
        registrations = [
            HookRegistration(
                harness_event=event,
                matcher=entry.matcher,
                command=command,
                rulepack=rulepack,
            )
            for table in tables
            for event, entries in EVENT_TABLE.validate_python(table).items()
            for entry in entries
            for command in entry.list_commands()
            if (rulepack := parse_rulepack_command(command))
        ]
    except (OSError, ValueError) as error:
        return HookFile(harness=harness, path=path, error=str(error))
    return HookFile(harness=harness, path=path, registrations=registrations)


def discover_hook_files(*, project: Path, home: Path) -> list[HookFile]:
    """Every existing project and user hook file of each supported harness."""
    return [
        read_hook_file(harness=harness, path=path)
        for harness in HARNESS_SETUPS
        for path in (
            *(project / name for name in harness.project_files),
            *(home / name for name in harness.user_files),
        )
        if path.is_file()
    ]
