import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ResolvedConfig,
    Severity,
    find_user_rules,
    locate_project,
    resolve_config,
)
from rulepack.lint import (
    LintRun,
    ScanSelection,
    StepResult,
    run_lint_scan,
    select_files,
    select_scan,
)
from rulepack.utils import (
    StrictModel,
    apply_deadline,
    find_git_root,
    format_relative_posix,
    measure_phase,
    normalize_file_key,
)

from .attribution import collect_changed_lines
from .events import HookEvent
from .format import (
    POST_EDIT_CHAR_BUDGET,
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    ProjectScan,
    SessionScope,
)
from .harnesses import HookInput
from .report import FindingsReporter

DEFAULT_MIN_SEVERITY: dict[HookEvent, Severity] = {
    "post-edit": "error",
    "stop": "warning",
}
# Below Antigravity and Cursor defaults (~30s); Claude Code and Codex default to 600s.
HOOK_TIMEOUT = 10.0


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


class HookRunner(StrictModel):
    started: float = Field(description="Monotonic start shared by all project scans.")
    min_severity: Severity | None = Field(
        default=None,
        description="The --min-severity flag; unset uses the event's default.",
    )
    event: HookEvent = Field(description="Hook operation requested by the CLI.")

    def scan(self, payload: HookInput) -> Iterator[ProjectScan]:
        if self.event == "post-edit":
            yield from self._scan_edited_projects(payload)
        elif not payload.continuation:
            yield self._scan_changed_files(
                directory=payload.directory, session=payload.session_id
            )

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
            raise subprocess.TimeoutExpired("rulepack lint", HOOK_TIMEOUT)
        with apply_deadline(deadline):
            selection = (
                select_scan(config=config, changed=True, uncommitted=True)
                if files is None
                else ScanSelection(files=files)
            )
            run = LintRun(config=config, selection=selection, json_output=True)
            result = run_lint_scan(run, user_rules=find_user_rules())
            scan = result.step
            scanned_files = {
                normalize_file_key(path, root=config.root)
                for path in result.selection.files or []
            }
            can_process_scan = not scan.skipped and not scan.has_engine_error()
            if can_process_scan and scan.findings:
                finding_files = {
                    normalize_file_key(finding.file or "", root=config.root)
                    for finding in scan.findings
                }
                changed = collect_changed_lines(finding_files, root=config.root)
                scan = changed.keep_attributable(scan, root=config.root)
        if not can_process_scan or not session.strip():
            return ProjectScan(project=project, scan=scan)
        return ProjectScan(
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
            return ProjectScan(scan=StepResult(ok=True))
        return self._scan_files(
            config=config,
            files=None,
            session=session,
        )

    def _scan_edited_projects(
        self,
        payload: HookInput,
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
