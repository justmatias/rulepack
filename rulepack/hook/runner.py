import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import assert_never

from rulepack.adapters.runtime import measure_phase
from rulepack.config import (
    Severity,
    find_git_root,
    find_user_rules,
    locate_project,
    resolve_config,
)
from rulepack.core.errors import OPERATIONAL_ERRORS, DeadlineExceededError, LintError
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.hook import (
    HookEvent,
    HookInput,
    HookResult,
    PostEditInput,
    ProjectScan,
    SessionScope,
    StopInput,
    TrackedScan,
)
from rulepack.core.models.lint import (
    EmptySelection,
    ExplicitFiles,
    FindingsLintRun,
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepSkipped,
    judge_findings,
    list_selected_files,
)
from rulepack.core.ports import RuleEngine, SourceVcs, WorkspaceVcs
from rulepack.core.shared import (
    apply_deadline,
    format_relative_posix,
    normalize_file_key,
)
from rulepack.lint import (
    run_lint_scan,
    select_files,
    select_scan,
)

from .format import POST_EDIT_CHAR_BUDGET, STOP_CHAR_BUDGET, FindingsFormatter
from .harnesses import select_harness
from .state import FindingsReporter

DEFAULT_MIN_SEVERITY: dict[HookEvent, Severity] = {
    "post-edit": "error",
    "stop": "warning",
}
# Below Antigravity and Cursor defaults (~30s); Claude Code and Codex default to 600s.
HOOK_TIMEOUT = 10.0
HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, ValueError)


def resolve_hook_config(start: Path) -> ResolvedConfig | None:
    with measure_phase("config"):
        config = resolve_config(start=start)
    if config.file or find_user_rules():
        return config
    return None


def group_paths_by_project(
    directory: Path, paths: list[Path]
) -> dict[Path, list[Path]]:
    """The edited paths inside the workspace, keyed by their project root."""
    workspace = find_git_root(directory) or directory
    projects: dict[Path, list[Path]] = {}
    user_rules = find_user_rules()
    for path in paths:
        if not path.is_relative_to(workspace):
            continue
        project = locate_project(path.parent)
        if project.git_root is None:
            project = locate_project(directory)
        if project.config_file or user_rules:
            projects.setdefault(project.root, []).append(path)
    return projects


@dataclass(frozen=True, slots=True, kw_only=True)
class HookRunner:
    """One hook call's scans.

    `started` is the monotonic start shared by all project scans. `min_severity`
    is the --min-severity flag; unset uses the event's default.
    """

    started: float
    event: HookEvent
    workspace: WorkspaceVcs
    sources: SourceVcs
    engine: RuleEngine
    min_severity: Severity | None = None

    def scan(self, payload: HookInput) -> Iterator[ProjectScan]:
        match payload:
            case PostEditInput():
                yield from self._scan_edited_projects(payload)
            case StopInput(continuation=False):
                yield self._scan_changed_files(
                    directory=payload.directory, session=payload.session_id
                )
            case StopInput():
                pass
            case _ as unreachable:
                assert_never(unreachable)

    def report(self, pending: list[ProjectScan]) -> list[str]:
        command = "rulepack lint --json"
        if find_user_rules():
            command += " --personal-rules"
        if self.event == "stop":
            command += " --changed"
        formatter = FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET
            if self.event == "stop"
            else POST_EDIT_CHAR_BUDGET,
            retrieval_command=command,
        )
        reporter = FindingsReporter(
            min_severity=self.min_severity or DEFAULT_MIN_SEVERITY[self.event],
            deadline=self.started + HOOK_TIMEOUT,
            formatter=formatter,
        )
        return reporter.report(pending)

    def _scan_files(
        self,
        *,
        config: ResolvedConfig,
        files: list[Path] | None,
        session: str,
        project: str = "",
    ) -> ProjectScan:
        deadline = self.started + HOOK_TIMEOUT
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DeadlineExceededError("timed out (time budget exhausted)")
        with apply_deadline(deadline, clock=time.monotonic):
            selection = (
                select_scan(
                    config=config,
                    vcs=self.workspace,
                    changed=True,
                    uncommitted=True,
                )
                if files is None
                else ExplicitFiles(files=files)
            )
            if isinstance(selection, EmptySelection):
                return ProjectScan(project=project, scan=StepPassed())
            run = FindingsLintRun(config=config, selection=selection)
            result = run_lint_scan(
                run=run,
                workspace=self.workspace,
                sources=self.sources,
                engine=self.engine,
                user_rules=find_user_rules(),
            )
            scan = result.step
            scanned_files = {
                normalize_file_key(path, root=config.root)
                for path in list_selected_files(result.selection)
            }
            match scan:
                case StepSkipped() | StepFailedError():
                    return ProjectScan(project=project, scan=scan)
                case StepFailedFindings(findings=findings):
                    # Keep the findings on uncommitted changes, or all when Git can't say.
                    try:
                        changed = self.workspace.read_changed_lines(
                            root=config.root,
                            files=scan.list_finding_files(root=config.root),
                        )
                    except (LintError, DeadlineExceededError):
                        pass
                    else:
                        scan = judge_findings(
                            changed.keep_touched(findings, root=config.root)
                        )
                case StepPassed() | StepFailedReport():
                    pass
                case _ as unreachable:
                    assert_never(unreachable)
        if not session.strip():
            return ProjectScan(project=project, scan=scan)
        return TrackedScan(
            project=project,
            scan=scan,
            scope=SessionScope(
                session=session, root=config.root, scanned_files=scanned_files
            ),
        )

    def _scan_changed_files(
        self,
        *,
        directory: Path,
        session: str,
    ) -> ProjectScan:
        """The changed files' findings not yet reported in this session."""
        config = resolve_hook_config(directory)
        if config is None or (config.git_root is None and config.file is None):
            return ProjectScan(scan=StepPassed())
        return self._scan_files(
            config=config,
            files=None,
            session=session,
        )

    def _scan_edited_projects(
        self,
        payload: PostEditInput,
    ) -> Iterator[ProjectScan]:
        directory = payload.directory
        projects = group_paths_by_project(directory, payload.paths)
        for root, paths in sorted(projects.items()):
            config = resolve_hook_config(root)
            if not config or not (files := select_files(config, paths)):
                continue
            label = ""
            if len(projects) > 1:
                label = format_relative_posix(
                    path=root, root=find_git_root(directory) or directory
                )
            yield self._scan_files(
                config=config,
                files=files,
                session=payload.session_id,
                project=label,
            )


# pylint: disable-next=too-many-arguments  # the ports are bundled in a later PR
def run_hook_event(
    *,
    payload_text: str,
    event: HookEvent,
    min_severity: Severity | None,
    started: float,
    workspace: WorkspaceVcs,
    sources: SourceVcs,
    engine: RuleEngine,
) -> HookResult:
    """Scan for one hook call, keeping finished scans when a later one fails."""
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
        event=event,
        workspace=workspace,
        sources=sources,
        engine=engine,
    )
    warnings: list[str] = []
    scans: list[ProjectScan] = []
    try:
        harness = select_harness(payload_text, event)
    except HOOK_ERRORS as error:
        return HookResult(warnings=[f"rulepack hook: scan incomplete: {error}"])
    try:
        scans.extend(
            item
            for item in runner.scan(harness.request)
            if harness.report_errors or not isinstance(item.scan, StepFailedError)
        )
    except DeadlineExceededError:
        warnings.append(
            "rulepack hook: scan incomplete: timed out (time budget exhausted)"
        )
    except HOOK_ERRORS as error:
        warnings.append(f"rulepack hook: scan incomplete: {error}")
    if not scans:
        return HookResult(warnings=warnings)
    try:
        findings = runner.report(scans)
    except HOOK_ERRORS as error:
        warnings.append(f"rulepack hook: report unavailable: {error}")
        return HookResult(warnings=warnings)
    if not findings:
        return HookResult(warnings=warnings)
    result = harness.write("\n".join(findings))
    return result.model_copy(update={"warnings": warnings})
