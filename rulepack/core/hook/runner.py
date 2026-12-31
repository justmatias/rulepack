import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import assert_never

from rulepack.core.errors import OPERATIONAL_ERRORS, DeadlineExceededError, LintError
from rulepack.core.lint import (
    keep_changed_lines,
    run_lint_scan,
    select_files,
    select_scan,
)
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
    StepPassed,
    StepSkipped,
    list_selected_files,
)
from rulepack.core.ports import HookEventDeps, ProjectStore
from rulepack.core.shared import (
    Severity,
    apply_deadline,
    format_relative_posix,
    normalize_file_key,
)

from .format import POST_EDIT_CHAR_BUDGET, STOP_CHAR_BUDGET, FindingsFormatter
from .history import FindingsReporter
from .policy import DEFAULT_MIN_SEVERITY, list_scanning_events

# Below Antigravity and Cursor defaults (~30s); Claude Code and Codex default to 600s.
HOOK_TIMEOUT = 10.0
HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, ValueError)


def group_paths_by_project(
    *,
    directory: Path,
    paths: list[Path],
    projects: ProjectStore,
    user_rules: Path | None,
) -> dict[Path, list[Path]]:
    workspace = projects.locate(directory).git_root or directory
    grouped: dict[Path, list[Path]] = {}
    for path in paths:
        if not path.is_relative_to(workspace):
            continue
        project = projects.locate(path.parent)
        if project.git_root is None:
            project = projects.locate(directory)
        events = list_scanning_events(
            config_file=project.config_file,
            git_root=project.git_root,
            user_rules=user_rules,
        )
        if "post-edit" in events:
            grouped.setdefault(project.root, []).append(path)
    return grouped


# No slots: `cached_property` stores its value in the instance dictionary.
@dataclass(frozen=True, kw_only=True)
class HookRunner:
    """`started` is the monotonic start shared by all project scans. `min_severity`
    is the --min-severity flag; unset uses the event's default.
    """

    started: float
    event: HookEvent
    deps: HookEventDeps
    min_severity: Severity | None = None

    @cached_property
    def user_rules(self) -> Path | None:
        return self.deps.lint.packs.projects.find_user_rules()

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
        if self.user_rules:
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
            state_store=self.deps.state_store,
            clock=self.deps.clock,
            min_severity=self.min_severity or DEFAULT_MIN_SEVERITY[self.event],
            deadline=self.started + HOOK_TIMEOUT,
            formatter=formatter,
        )
        return reporter.report(pending, projects=self.deps.lint.packs.projects)

    def _scan_files(
        self,
        *,
        config: ResolvedConfig,
        files: list[Path] | None,
        session: str,
        project: str = "",
    ) -> ProjectScan:
        deadline = self.started + HOOK_TIMEOUT
        remaining = deadline - self.deps.clock()
        if remaining <= 0:
            raise DeadlineExceededError("timed out (time budget exhausted)")
        with apply_deadline(deadline, clock=self.deps.clock):
            selection = (
                select_scan(
                    config=config,
                    vcs=self.deps.lint.vcs,
                    projects=self.deps.lint.packs.projects,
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
                deps=self.deps.lint,
                user_rules=self.user_rules,
            )
            scan = result.step
            scanned_files = {
                normalize_file_key(path, root=config.root)
                for path in list_selected_files(result.selection)
            }
            match scan:
                case StepSkipped() | StepFailedError():
                    return ProjectScan(project=project, scan=scan)
                case StepPassed() | StepFailedFindings():
                    # Keep the findings on uncommitted changes, or all when Git can't say.
                    with contextlib.suppress(LintError, DeadlineExceededError):
                        scan = keep_changed_lines(
                            root=config.root,
                            base="HEAD",
                            step=scan,
                            vcs=self.deps.lint.vcs,
                        )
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

    def _resolve_config(self, start: Path) -> ResolvedConfig:
        with self.deps.lint.observe_phase("config"):
            return self.deps.lint.packs.projects.resolve_config(start=start)

    def _scan_changed_files(
        self,
        *,
        directory: Path,
        session: str,
    ) -> ProjectScan:
        config = self._resolve_config(directory)
        events = list_scanning_events(
            config_file=config.file,
            git_root=config.git_root,
            user_rules=self.user_rules,
        )
        if "stop" not in events:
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
        projects = self.deps.lint.packs.projects
        grouped = group_paths_by_project(
            directory=directory,
            paths=payload.paths,
            projects=projects,
            user_rules=self.user_rules,
        )
        for root, paths in sorted(grouped.items()):
            config = self._resolve_config(root)
            if not (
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
    deps: HookEventDeps,
) -> HookRunOutcome:
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
        event=event,
        deps=deps,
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
