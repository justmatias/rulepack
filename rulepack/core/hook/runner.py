from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import assert_never

from rulepack.core.errors import OPERATIONAL_ERRORS, DeadlineExceededError, LintError
from rulepack.core.lint import run_lint_scan, select_files, select_scan
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.hook import (
    HookEvent,
    HookInput,
    HookRunOutcome,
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
from rulepack.core.ports import HookEventPorts, LintPorts, ProjectStore
from rulepack.core.shared import (
    Severity,
    apply_deadline,
    format_relative_posix,
    normalize_file_key,
)

from .format import POST_EDIT_CHAR_BUDGET, STOP_CHAR_BUDGET, FindingsFormatter
from .history import FindingsReporter
from .policy import DEFAULT_MIN_SEVERITY

# Below Antigravity and Cursor defaults (~30s); Claude Code and Codex default to 600s.
HOOK_TIMEOUT = 10.0
HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, ValueError)


def resolve_hook_config(start: Path, *, ports: LintPorts) -> ResolvedConfig | None:
    projects = ports.packs.projects
    with ports.observe_phase("config"):
        config = projects.resolve_config(start=start)
    if config.file or projects.find_user_rules():
        return config
    return None


def group_paths_by_project(
    *, directory: Path, paths: list[Path], projects: ProjectStore
) -> dict[Path, list[Path]]:
    """The edited paths inside the workspace, keyed by their project root."""
    workspace = projects.locate(directory).git_root or directory
    grouped: dict[Path, list[Path]] = {}
    user_rules = projects.find_user_rules()
    for path in paths:
        if not path.is_relative_to(workspace):
            continue
        project = projects.locate(path.parent)
        if project.git_root is None:
            project = projects.locate(directory)
        if project.config_file or user_rules:
            grouped.setdefault(project.root, []).append(path)
    return grouped


@dataclass(frozen=True, slots=True, kw_only=True)
class HookRunner:
    """One hook call's scans.

    `started` is the monotonic start shared by all project scans. `min_severity`
    is the --min-severity flag; unset uses the event's default.
    """

    started: float
    event: HookEvent
    ports: HookEventPorts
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
        if self.ports.lint.packs.projects.find_user_rules():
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
            state_store=self.ports.state_store,
            clock=self.ports.clock,
            min_severity=self.min_severity or DEFAULT_MIN_SEVERITY[self.event],
            deadline=self.started + HOOK_TIMEOUT,
            formatter=formatter,
        )
        return reporter.report(pending, projects=self.ports.lint.packs.projects)

    def _scan_files(
        self,
        *,
        config: ResolvedConfig,
        files: list[Path] | None,
        session: str,
        project: str = "",
    ) -> ProjectScan:
        deadline = self.started + HOOK_TIMEOUT
        remaining = deadline - self.ports.clock()
        if remaining <= 0:
            raise DeadlineExceededError("timed out (time budget exhausted)")
        with apply_deadline(deadline, clock=self.ports.clock):
            selection = (
                select_scan(
                    config=config,
                    vcs=self.ports.lint.vcs,
                    projects=self.ports.lint.packs.projects,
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
                ports=self.ports.lint,
                user_rules=self.ports.lint.packs.projects.find_user_rules(),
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
                        changed = self.ports.lint.vcs.read_changed_lines(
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
        config = resolve_hook_config(directory, ports=self.ports.lint)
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
        projects = self.ports.lint.packs.projects
        grouped = group_paths_by_project(
            directory=directory, paths=payload.paths, projects=projects
        )
        for root, paths in sorted(grouped.items()):
            config = resolve_hook_config(root, ports=self.ports.lint)
            if not config or not (
                files := select_files(config=config, paths=paths, projects=projects)
            ):
                continue
            label = ""
            if len(grouped) > 1:
                label = format_relative_posix(
                    path=root, root=projects.locate(directory).git_root or directory
                )
            yield self._scan_files(
                config=config,
                files=files,
                session=payload.session_id,
                project=label,
            )


# pylint: disable-next=too-many-arguments  # core takes a harness's fields, not it
def run_hook_event(
    *,
    request: HookInput,
    event: HookEvent,
    report_errors: bool,
    min_severity: Severity | None,
    started: float,
    ports: HookEventPorts,
) -> HookRunOutcome:
    """Scan for one hook call, keeping finished scans when a later one fails."""
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
        event=event,
        ports=ports,
    )
    warnings: list[str] = []
    scans: list[ProjectScan] = []
    try:
        scans.extend(
            item
            for item in runner.scan(request)
            if report_errors or not isinstance(item.scan, StepFailedError)
        )
    except DeadlineExceededError:
        warnings.append(
            "rulepack hook: scan incomplete: timed out (time budget exhausted)"
        )
    except HOOK_ERRORS as error:
        warnings.append(f"rulepack hook: scan incomplete: {error}")
    if not scans:
        return HookRunOutcome(warnings=warnings)
    try:
        lines = runner.report(scans)
    except HOOK_ERRORS as error:
        warnings.append(f"rulepack hook: report unavailable: {error}")
        return HookRunOutcome(warnings=warnings)
    return HookRunOutcome(warnings=warnings, lines=lines)
