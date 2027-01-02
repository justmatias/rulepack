from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import Field, InstanceOf, PositiveInt

from rulepack.core.models.lint import Finding, FindingsStepResult
from rulepack.core.shared import BoundaryModel, StrictModel

HookEvent = Literal["post-edit", "stop"]


class HookResult(StrictModel):
    stdout: str = Field(default="")
    stderr: str = Field(default="")
    exit_code: int = Field(default=0)


class SessionInput(StrictModel):
    directory: Path
    session_id: str


class PostEditInput(SessionInput):
    paths: list[Path]


class StopInput(SessionInput):
    continuation: bool


type HookInput = PostEditInput | StopInput


class HookRunOutcome(StrictModel):
    warnings: list[str] = Field(default_factory=list)
    lines: list[str] = Field(default_factory=list)


class HarnessSetup(StrictModel):
    name: str
    slug: str
    project_files: tuple[str, ...]
    user_files: tuple[str, ...]
    events: dict[HookEvent, str]
    edit_tools: tuple[str, ...]
    matcher: str
    named_sets: bool = Field(
        default=False,
    )
    manual_check: str
    flat_events: dict[HookEvent, dict[str, str]] = Field(
        default_factory=dict,
    )
    new_file_fields: dict[str, int] = Field(default_factory=dict)

    def split_scope_paths(
        self,
        *,
        user_scope: bool,
        project: Path,
        home: Path,
        resolve: Callable[[Path], Path],
    ) -> tuple[list[Path], list[Path]]:
        """The chosen scope's hook files, then the other's that it does not reach."""
        project_paths = [project / name for name in self.project_files]
        user_paths = [home / name for name in self.user_files]
        chosen, other = (
            (user_paths, project_paths) if user_scope else (project_paths, user_paths)
        )
        # A project that is the home directory reaches the same files in both scopes.
        resolved = {resolve(path) for path in chosen}
        return chosen, [path for path in other if resolve(path) not in resolved]

    def list_hook_paths(
        self, *, project: Path, home: Path, resolve: Callable[[Path], Path]
    ) -> list[Path]:
        """Project files, then user files, each file once."""
        paths, others = self.split_scope_paths(
            user_scope=False, project=project, home=home, resolve=resolve
        )
        unique: dict[Path, Path] = {}
        for path in (*paths, *others):
            # Two names can reach one file, which is then read under the first.
            unique.setdefault(resolve(path), path)
        return list(unique.values())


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
    type: str = Field(default="command")
    command: str | None = Field(default=None)

    @property
    def shell_command(self) -> str | None:
        return (self.command or None) if self.type == "command" else None


class FlatHandler(HookHandler):
    matcher: str | None

    def list_commands(self) -> list[str]:
        return [command] if (command := self.shell_command) else []


class MatcherGroup(BoundaryModel):
    matcher: str | None
    hooks: list[HookHandler]

    def list_commands(self) -> list[str]:
        return [command for hook in self.hooks if (command := hook.shell_command)]


HookEntry = FlatHandler | MatcherGroup


class RulepackCommand(StrictModel):
    executable: str
    event: str


class HookRegistration(StrictModel):
    harness_event: str
    matcher: str | None
    command: str
    hook_set: str | None
    rulepack: RulepackCommand


class HookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    location: str
    text: str
    document: dict[str, object]
    registrations: list[HookRegistration]


class RawHookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    content: bytes


class UnreadableRawHookFile(StrictModel):
    harness: HarnessSetup
    path: Path
    error: InstanceOf[Exception]


RawHookFileRead = RawHookFile | UnreadableRawHookFile


class UnreadableHookFile(UnreadableRawHookFile):
    location: str


HookFileRead = HookFile | UnreadableHookFile


class SettingsChange(StrictModel):
    path: Path
    location: str
    before: str
    after: str
    commands: list[str]


class PlanReport(StrictModel):
    locations: list[str]
    notes: list[str]
    warnings: list[str]
    manual_entry: str = Field(default="")


class SettingsPlan(PlanReport):
    changes: list[SettingsChange]


class BlockedPlan(PlanReport):
    error: str


DoctorStatus = Literal["pass", "fail", "manual"]


class DoctorCheck(StrictModel):
    status: DoctorStatus
    subject: str
    message: str


class SessionScope(StrictModel):
    session: str = Field(pattern=r"\S")
    root: Path
    scanned_files: set[str]


class ProjectScan(StrictModel):
    project: str = Field(
        default="",
    )
    scan: FindingsStepResult


class TrackedScan(ProjectScan):
    scope: SessionScope


class FindingsReport(StrictModel):
    lines: list[str]
    shown: dict[str, list[Finding]] = Field(
        description="The findings the lines show, by project."
    )


# Reported finding-key counts by normalized relative file path.
ReportedCounts = dict[str, dict[str, PositiveInt]]


class SessionState(BoundaryModel):
    files: ReportedCounts = Field(
        default_factory=dict,
    )
