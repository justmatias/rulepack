from pathlib import Path
from typing import Literal

from pydantic import Field, InstanceOf, PositiveInt

from rulepack.core.models.lint import Finding, StepResult
from rulepack.core.shared import BoundaryModel, StrictModel

HookEvent = Literal["post-edit", "stop"]


class HookResult(StrictModel):
    """What the CLI has to print after a hook run, and how to exit."""

    stdout: str = Field(default="", description="Text for stdout, written as is.")
    stderr: str = Field(default="", description="Text for stderr, written as is.")
    exit_code: int = Field(default=0, description="Exit code of the hook command.")


class SessionInput(StrictModel):
    """What every hook event's input carries."""

    directory: Path = Field(description="Resolved working directory.")
    session_id: str = Field(description="History key, empty for an anonymous scan.")


class PostEditInput(SessionInput):
    paths: list[Path] = Field(description="Edited paths for this invocation.")


class StopInput(SessionInput):
    continuation: bool = Field(description="Whether a stop already triggered a retry.")


type HookInput = PostEditInput | StopInput


class HookRunOutcome(StrictModel):
    """What one hook call found, before a harness renders it."""

    warnings: list[str] = Field(default_factory=list, description="Lines to log.")
    lines: list[str] = Field(
        default_factory=list, description="Report lines; empty for nothing to say."
    )


class HarnessSetup(StrictModel):
    """Where one agent harness keeps its hooks and how rulepack registers in them."""

    name: str = Field(description="Harness name shown to the user.")
    slug: str = Field(description="Value of `--harness` that selects it.")
    project_files: tuple[str, ...] = Field(
        description="Hook files relative to the project root."
    )
    user_files: tuple[str, ...] = Field(
        description="Hook files relative to the home directory."
    )
    events: dict[HookEvent, str] = Field(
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
    flat_events: dict[HookEvent, dict[str, str]] = Field(
        default_factory=dict,
        description="Hook events registered as a bare handler instead of a matcher"
        " group, with the fields it carries beside its command and matcher.",
    )
    new_file_fields: dict[str, int] = Field(
        default_factory=dict, description="Fields only a new hook file starts with."
    )


CLAUDE_SETUP = HarnessSetup(
    name="Claude Code",
    slug="claude",
    project_files=(".claude/settings.json", ".claude/settings.local.json"),
    user_files=(".claude/settings.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("Edit", "Write"),
    matcher="Edit|MultiEdit|Write",
    manual_check=(
        "Claude Code reads hooks when a session starts. After changing them,"
        " restart the session or review them with /hooks."
    ),
)
CODEX_SETUP = HarnessSetup(
    name="Codex",
    slug="codex",
    project_files=(".codex/hooks.json",),
    user_files=(".codex/hooks.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("apply_patch",),
    matcher="apply_patch",
    manual_check=(
        "Codex runs a project's hooks only after you trust them."
        " Review them with /hooks."
    ),
)
CURSOR_SETUP = HarnessSetup(
    name="Cursor",
    slug="cursor",
    project_files=(".cursor/hooks.json",),
    user_files=(".cursor/hooks.json",),
    events={"post-edit": "postToolUse", "stop": "stop"},
    edit_tools=("Write", "StrReplace"),
    matcher="Write|StrReplace|search_replace",
    flat_events={"post-edit": {}, "stop": {}},
    new_file_fields={"version": 1},
    manual_check=(
        "Cursor shows findings only through postToolUse additional_context and"
        " the stop followup_message. Confirm that both reach the agent in a"
        " session."
    ),
)
ANTIGRAVITY_SETUP = HarnessSetup(
    name="Antigravity",
    slug="antigravity",
    project_files=(".agents/hooks.json",),
    user_files=(".gemini/config/hooks.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("write_file", "edit_file"),
    matcher="^(write_file|edit_file)$",
    named_sets=True,
    flat_events={"stop": {"type": "command"}},
    manual_check=(
        "Antigravity applies post-edit findings with overwriteResult, which"
        " needs App 2.38.0 or CLI 1.5.22 or later."
    ),
)
HARNESS_SETUPS = (
    CLAUDE_SETUP,
    CODEX_SETUP,
    CURSOR_SETUP,
    ANTIGRAVITY_SETUP,
)


class HookHandler(BoundaryModel):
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


class MatcherGroup(BoundaryModel):
    """A matcher with nested handlers, which alone run commands."""

    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    hooks: list[HookHandler] = Field(description="Handlers the matcher runs.")

    def list_commands(self) -> list[str]:
        return [command for hook in self.hooks if (command := hook.shell_command)]


HookEntry = FlatHandler | MatcherGroup


class RulepackCommand(StrictModel):
    executable: str = Field(
        description="Program the shell starts to run rulepack, never run."
    )
    event: str = Field(description="Word after `rulepack hook`, empty when missing.")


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


class RawHookFile(StrictModel):
    harness: HarnessSetup = Field(description="Harness that reads this file.")
    path: Path = Field(description="Location of the hook file.")
    content: bytes = Field(description="File content, empty when missing.")


class UnreadableRawHookFile(StrictModel):
    harness: HarnessSetup = Field(description="Harness that reads this file.")
    path: Path = Field(description="Location of the hook file.")
    error: InstanceOf[Exception] = Field(description="Why the file could not be read.")


RawHookFileRead = RawHookFile | UnreadableRawHookFile


class UnreadableHookFile(UnreadableRawHookFile):
    """A hook file that could not be read or parsed."""


HookFileRead = HookFile | UnreadableHookFile


class SettingsChange(StrictModel):
    path: Path = Field(description="Settings file to change.")
    location: str = Field(description="The path as shown to the user.")
    before: str = Field(description="Current content, empty when missing.")
    after: str = Field(description="Content after the change.")
    commands: list[str] = Field(description="Hook commands the change adds or removes.")


class PlanReport(StrictModel):
    locations: list[str] = Field(description="The files the plan may change.")
    notes: list[str] = Field(description="Notes on hooks the plan leaves as they are.")
    warnings: list[str] = Field(description="Problems that do not stop the change.")
    manual_entry: str = Field(
        default="", description="JSON to add by hand, empty when none."
    )


class SettingsPlan(PlanReport):
    changes: list[SettingsChange] = Field(description="One change per file to rewrite.")


class BlockedPlan(PlanReport):
    error: str = Field(description="Why no file must be changed.")


DoctorStatus = Literal["pass", "fail", "manual"]


class DoctorCheck(StrictModel):
    status: DoctorStatus = Field(
        description="pass and fail are verified; manual needs the user to confirm."
    )
    subject: str = Field(description="What the check is about.")
    message: str = Field(description="The result, with a fix for a failure.")


class SessionScope(StrictModel):
    """What a session's history needs from one project's scan."""

    session: str = Field(pattern=r"\S", description="Harness session identity.")
    root: Path = Field(description="Project root.")
    scanned_files: set[str] = Field(
        description="Project-relative files selected by lint."
    )


class ProjectScan(StrictModel):
    """One project's scan outcome, with its label for multi-project reports."""

    project: str = Field(
        default="",
        description="Project label relative to the workspace; empty for one project.",
    )
    scan: StepResult = Field(description="The scan result for this project.")


class TrackedScan(ProjectScan):
    """A scan whose findings are recorded in a session's history."""

    scope: SessionScope = Field(description="Session history to update.")


class FindingsReport(StrictModel):
    """The report's lines and the findings it left out to fit its budget."""

    lines: list[str] = Field(
        default_factory=list, description="Report lines; empty for clean scans."
    )
    omitted: dict[str, list[Finding]] = Field(
        default_factory=dict,
        description="Findings left out of the report, keyed by project label.",
    )


# Reported finding-key counts by normalized relative file path.
ReportedCounts = dict[str, dict[str, PositiveInt]]


class SessionState(BoundaryModel):
    """Reported finding counts per scanned file for one project and session."""

    files: ReportedCounts = Field(
        default_factory=dict,
        description="Map of normalized relative file path to reported finding-key counts.",
    )
