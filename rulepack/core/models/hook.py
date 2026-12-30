from pathlib import Path
from typing import Literal

from pydantic import Field, InstanceOf, PositiveInt

from rulepack.core.models.lint import Finding, StepResult
from rulepack.core.shared import BoundaryModel, StrictModel

HookEvent = Literal["post-edit", "stop"]


class HookResult(StrictModel):
    stdout: str = Field(default="")
    stderr: str = Field(default="")
    exit_code: int = Field(default=0)


class SessionInput(StrictModel):
    directory: Path
    session_id: str = Field(description="History key, empty for an anonymous scan.")


class PostEditInput(SessionInput):
    paths: list[Path]


class StopInput(SessionInput):
    continuation: bool


type HookInput = PostEditInput | StopInput


class HookRunOutcome(StrictModel):
    warnings: list[str] = Field(default_factory=list)
    lines: list[str] = Field(
        default_factory=list, description="Report lines; empty for nothing to say."
    )


class HarnessSetup(StrictModel):
    name: str
    slug: str = Field(description="Value of `--harness` that selects it.")
    project_files: tuple[str, ...] = Field(
        description="Hook files relative to the project root."
    )
    user_files: tuple[str, ...] = Field(
        description="Hook files relative to the home directory."
    )
    events: dict[HookEvent, str]
    edit_tools: tuple[str, ...] = Field(
        description="Tool names the post-edit matcher must select."
    )
    matcher: str
    named_sets: bool = Field(
        default=False,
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
        return (self.command or None) if self.type == "command" else None


class FlatHandler(HookHandler):
    matcher: str | None = Field(description="Tool matcher, None to match every tool.")

    def list_commands(self) -> list[str]:
        return [command] if (command := self.shell_command) else []


class MatcherGroup(BoundaryModel):
    """A matcher with nested handlers, which alone run commands."""

    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    hooks: list[HookHandler]

    def list_commands(self) -> list[str]:
        return [command for hook in self.hooks if (command := hook.shell_command)]


HookEntry = FlatHandler | MatcherGroup


class RulepackCommand(StrictModel):
    executable: str = Field(
        description="Program the shell starts to run rulepack, never run."
    )
    event: str = Field(description="Word after `rulepack hook`, empty when missing.")


class HookRegistration(StrictModel):
    harness_event: str
    matcher: str | None = Field(description="Tool matcher, None to match every tool.")
    command: str
    hook_set: str | None = Field(
        description="Named hook set holding it, None when the file has no sets."
    )
    rulepack: RulepackCommand


class HookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    text: str = Field(description="File content, empty when missing.")
    document: dict[str, object]
    registrations: list[HookRegistration]


class RawHookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    content: bytes = Field(description="File content, empty when missing.")


class UnreadableRawHookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    error: InstanceOf[Exception]


RawHookFileRead = RawHookFile | UnreadableRawHookFile


class UnreadableHookFile(UnreadableRawHookFile):
    pass


HookFileRead = HookFile | UnreadableHookFile


class SettingsChange(StrictModel):
    path: Path
    location: str
    before: str = Field(description="Current content, empty when missing.")
    after: str
    commands: list[str]


class PlanReport(StrictModel):
    locations: list[str]
    notes: list[str]
    warnings: list[str]
    manual_entry: str = Field(
        default="", description="JSON to add by hand, empty when none."
    )


class SettingsPlan(PlanReport):
    changes: list[SettingsChange]


class BlockedPlan(PlanReport):
    error: str


DoctorStatus = Literal["pass", "fail", "manual"]


class DoctorCheck(StrictModel):
    status: DoctorStatus = Field(
        description="pass and fail are verified; manual needs the user to confirm."
    )
    subject: str
    message: str


class SessionScope(StrictModel):
    session: str = Field(pattern=r"\S")
    root: Path
    scanned_files: set[str]


class ProjectScan(StrictModel):
    project: str = Field(
        default="",
        description="Project label relative to the workspace; empty for one project.",
    )
    scan: StepResult


class TrackedScan(ProjectScan):
    scope: SessionScope


class FindingsReport(StrictModel):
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
    files: ReportedCounts = Field(
        default_factory=dict,
    )
