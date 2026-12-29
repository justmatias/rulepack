import contextlib
import json
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.hook.format import STOP_CHAR_BUDGET, FindingsFormatter
from rulepack.core.models.hook import (
    DoctorCheck,
    FindingsReport,
    ProjectScan,
    SessionState,
)
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EmptySelection,
    Finding,
    StepFailedError,
    judge_findings,
)
from rulepack.core.ports import SessionStateStore, SessionStateTransaction, WorkspaceVcs
from rulepack.core.shared import limit_timeout
from tests.helpers.pure import (
    ANTIGRAVITY_HOOKS,
    DOCUMENTED_HOOK_FILES,
    make_claude_hooks,
)

RETRIEVAL_COMMAND = "rulepack lint --json"


def render_findings(
    *,
    findings: list[Finding] | None = None,
    messages: list[str] | None = None,
    budget: int = STOP_CHAR_BUDGET,
    command: str = RETRIEVAL_COMMAND,
) -> FindingsReport:
    scans = [ProjectScan(scan=judge_findings(findings or []))]
    if messages:
        scans.append(ProjectScan(scan=StepFailedError(messages=messages)))
    return FindingsFormatter(
        char_budget=budget,
        retrieval_command=command,
    ).format(scans)


class OtherScope(BaseModel):
    changed_user_scope: bool = Field(description="Whether the plan is for the user.")
    shown: str = Field(description="The other scope's file, as warnings show it.")


class LayoutCase(BaseModel):
    like: str = Field(description="Text of the file being rewritten.")
    rendered: str = Field(description="The new document in that layout.")


LAYOUT_CASES = {
    "new": LayoutCase(like="", rendered='{\n  "a": "é"\n}\n'),
    "tabs": LayoutCase(like='{\n\t"b": 1\n}\n', rendered='{\n\t"a": "é"\n}\n'),
    "crlf": LayoutCase(
        like='{\r\n    "b": 1\r\n}\r\n', rendered='{\r\n    "a": "é"\r\n}\r\n'
    ),
    "no final newline": LayoutCase(like='{\n  "b": 1\n}', rendered='{\n  "a": "é"\n}'),
}


class CoverageCase(BaseModel):
    harness: str = Field(description="Harness name doctor prints.")
    project_path: str = Field(description="Hook file relative to the project.")
    user_path: str = Field(description="Hook file relative to the home directory.")
    document: dict[str, object] = Field(description="Registers both events once.")
    post_edit_event: str = Field(description="Harness event that runs post-edit.")
    stop_event: str = Field(description="Harness event that runs stop.")
    hook_set: str = Field(default="", description="Set doctor names before events.")


COVERAGE_CASES = {
    "claude": CoverageCase(
        harness="Claude Code",
        project_path=".claude/settings.json",
        user_path=".claude/settings.json",
        document=DOCUMENTED_HOOK_FILES["claude"].document,
        post_edit_event="PostToolUse",
        stop_event="Stop",
    ),
    "codex": CoverageCase(
        harness="Codex",
        project_path=".codex/hooks.json",
        user_path=".codex/hooks.json",
        document=DOCUMENTED_HOOK_FILES["codex"].document,
        post_edit_event="PostToolUse",
        stop_event="Stop",
    ),
    "cursor": CoverageCase(
        harness="Cursor",
        project_path=".cursor/hooks.json",
        user_path=".cursor/hooks.json",
        document=DOCUMENTED_HOOK_FILES["cursor"].document,
        post_edit_event="postToolUse",
        stop_event="stop",
    ),
    "antigravity": CoverageCase(
        harness="Antigravity",
        project_path=".agents/hooks.json",
        user_path=".gemini/config/hooks.json",
        document=ANTIGRAVITY_HOOKS,
        post_edit_event="PostToolUse",
        stop_event="Stop",
        hook_set="set 'rulepack' ",
    ),
}


class PostEditUnderStopCase(BaseModel):
    command: str = Field(description="Command registered beside stop, under Stop.")
    reported_missing: bool = Field(description="Whether post-edit counts as missing.")


POST_EDIT_UNDER_STOP = {
    "wrong harness event counts": PostEditUnderStopCase(
        command="rulepack hook post-edit", reported_missing=False
    ),
    "unknown event does not count": PostEditUnderStopCase(
        command="rulepack hook postedit", reported_missing=True
    ),
}


class BrokenHookCase(BaseModel):
    document: dict[str, object] = Field(description="A broken Claude Code setup.")
    failure: str = Field(description="End of the FAIL line, after the file path.")


BROKEN_CLAUDE_HOOKS = {
    "matcher misses an edit tool": BrokenHookCase(
        document=make_claude_hooks(matcher="Write"),
        failure=" PostToolUse: Matcher 'Write' misses Edit, so those edits are not scanned.",
    ),
    "invalid matcher": BrokenHookCase(
        document=make_claude_hooks(matcher="Edit("),
        failure=" PostToolUse: Matcher 'Edit(' is not a valid regular expression",
    ),
    "unknown hook event": BrokenHookCase(
        document=make_claude_hooks(post_edit="rulepack hook postedit"),
        failure=" PostToolUse: `rulepack hook postedit` is not a hook event.",
    ),
    "unbalanced quote": BrokenHookCase(
        document=make_claude_hooks(post_edit='rulepack hook "'),
        failure=' PostToolUse: `rulepack hook "` is not a hook event.',
    ),
    "stop under the edit event": BrokenHookCase(
        document=make_claude_hooks(post_edit="rulepack hook stop"),
        failure=" PostToolUse: Claude Code runs `rulepack hook stop` on PostToolUse.",
    ),
    "missing executable": BrokenHookCase(
        document=make_claude_hooks(
            post_edit="missing-tool run rulepack hook post-edit"
        ),
        failure=" PostToolUse: 'missing-tool' is not on this shell's PATH.",
    ),
    "malformed table": BrokenHookCase(
        document={"hooks": {"Stop": {"command": "rulepack hook stop"}}},
        failure=": Cannot read hooks:",
    ),
}


class InstallCase(BaseModel):
    project_path: str = Field(description="File install writes in the project.")
    user_path: str = Field(description="File install writes in the home directory.")
    installed: dict[str, object] = Field(description="The documented setup.")
    populated: dict[str, object] = Field(description="Settings without rulepack.")
    merged: dict[str, object] = Field(description="`populated` after install.")


def render(document: dict[str, object], *, indent: int = 2) -> str:
    return json.dumps(document, indent=indent) + "\n"


def make_group_case(*, directory: str, name: str, matcher: str) -> InstallCase:
    """Claude Code and Codex, which nest handlers in matcher groups."""
    notify = {"hooks": [{"type": "command", "command": "notify"}]}
    format_edit = {"matcher": "Edit", "hooks": [{"type": "command", "command": "fmt"}]}
    post_edit = {
        "matcher": matcher,
        "hooks": [{"type": "command", "command": "rulepack hook post-edit"}],
    }
    stop = {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
    return InstallCase(
        project_path=f"{directory}/{name}",
        user_path=f"{directory}/{name}",
        installed=make_claude_hooks(matcher=matcher),
        populated={
            "model": "opus",
            "hooks": {"Stop": [notify], "PostToolUse": [format_edit]},
            "permissions": {"allow": ["Read"]},
        },
        merged={
            "model": "opus",
            "hooks": {"Stop": [notify, stop], "PostToolUse": [format_edit, post_edit]},
            "permissions": {"allow": ["Read"]},
        },
    )


CURSOR_DOCUMENT = DOCUMENTED_HOOK_FILES["cursor"].document

ANTIGRAVITY_DOCUMENT = DOCUMENTED_HOOK_FILES["antigravity-user"].document

FORMAT_SET = {"Stop": [{"type": "command", "command": "fmt"}], "note": []}

INSTALL_CASES = {
    "claude": make_group_case(
        directory=".claude", name="settings.json", matcher="Edit|MultiEdit|Write"
    ),
    "codex": make_group_case(
        directory=".codex", name="hooks.json", matcher="apply_patch"
    ),
    "cursor": InstallCase(
        project_path=".cursor/hooks.json",
        user_path=".cursor/hooks.json",
        installed=CURSOR_DOCUMENT,
        populated={"hooks": {"stop": [{"command": "notify"}]}, "extra": True},
        merged={
            "hooks": {
                "stop": [{"command": "notify"}, {"command": "rulepack hook stop"}],
                "postToolUse": [
                    {
                        "command": "rulepack hook post-edit",
                        "matcher": "Write|StrReplace|search_replace",
                    }
                ],
            },
            "extra": True,
        },
    ),
    "antigravity": InstallCase(
        project_path=".agents/hooks.json",
        user_path=".gemini/config/hooks.json",
        installed=ANTIGRAVITY_DOCUMENT,
        populated={"version": 1, "format": FORMAT_SET},
        merged={"version": 1, "format": FORMAT_SET, **ANTIGRAVITY_DOCUMENT},
    ),
}


class FileState(BaseModel):
    before: str | None = Field(description="Content before, None when missing.")
    after: str = Field(description="Content after install.")


def make_file_state(*, case: InstallCase, state: str) -> FileState:
    if state == "populated":
        return FileState(
            before=render(case.populated, indent=4),
            after=render(case.merged, indent=4),
        )
    if state == "installed":
        # Compact on purpose: a file with nothing to add is not reformatted.
        text = json.dumps(case.installed)
        return FileState(before=text, after=text)
    before = {"missing": None, "blank": " \n", "empty object": "{}"}[state]
    after = render(case.installed)
    return FileState(before=before, after=after.rstrip() if before == "{}" else after)


class RemovalCase(BaseModel):
    before: dict[str, object] = Field(description="Claude Code settings.")
    after: dict[str, object] = Field(description="`before` after uninstall.")


def make_group(*commands: str) -> dict[str, object]:
    return {"hooks": [{"type": "command", "command": item} for item in commands]}


REMOVAL_CASES = {
    "hand-added with options": RemovalCase(
        before={
            "hooks": {
                "Stop": [make_group("uv run rulepack hook stop --min-severity hint")]
            },
            "model": "opus",
        },
        after={"model": "opus"},
    ),
    "shared group": RemovalCase(
        before={"hooks": {"Stop": [make_group("notify", "rulepack hook stop 2>&1")]}},
        after={"hooks": {"Stop": [make_group("notify")]}},
    ),
    "already empty containers": RemovalCase(
        before={
            "hooks": {
                "PreToolUse": [],
                "Notification": [{"hooks": []}],
                "Stop": [make_group("rulepack hook stop")],
            }
        },
        after={"hooks": {"PreToolUse": [], "Notification": [{"hooks": []}]}},
    ),
}


def render_checks(checks: list[DoctorCheck]) -> str:
    return "".join(
        f"{check.status} {check.subject}: {check.message}\n" for check in checks
    )


class RecordingStateStore(SessionStateStore):
    """The SQLite store, noting when transactions open, load, save and close."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self._store = SqliteSessionStateStore()

    @contextlib.contextmanager
    def transaction(
        self, *, timeout: float
    ) -> Generator[SessionStateTransaction, None, None]:
        with self._store.transaction(timeout=timeout) as states:
            self.events.append("open")
            try:
                yield RecordingTransaction(states=states, events=self.events)
            finally:
                self.events.append("close")


@dataclass(frozen=True, slots=True)
class RecordingTransaction(SessionStateTransaction):
    states: SessionStateTransaction
    events: list[str]

    def load(self, *, root: Path, session: str) -> SessionState:
        self.events.append("load")
        return self.states.load(root=root, session=session)

    def save(self, *, root: Path, session: str, state: SessionState) -> None:
        self.events.append("save")
        self.states.save(root=root, session=session, state=state)


@dataclass(frozen=True, slots=True)
class RecordingWorkspaceVcs(WorkspaceVcs):
    """Another VCS's answers, noting each changed-lines call."""

    inner: WorkspaceVcs
    asked_files: list[set[str]] = field(default_factory=list)
    time_limits: list[float | None] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)

    def list_changed_files(
        self, *, root: Path, base_ref: str | None = None, uncommitted: bool = False
    ) -> EmptySelection | ChangedSelection:
        return self.inner.list_changed_files(
            root=root, base_ref=base_ref, uncommitted=uncommitted
        )

    def read_changed_lines(
        self, *, root: Path, files: set[str], base: str = "HEAD"
    ) -> ChangedLines:
        self.asked_files.append(files)
        self.time_limits.append(limit_timeout(None))
        for error in self.errors:
            raise error
        return self.inner.read_changed_lines(root=root, files=files, base=base)
