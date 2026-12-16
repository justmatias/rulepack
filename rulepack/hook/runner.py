import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from operator import attrgetter
from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ResolvedConfig,
    Severity,
    find_config_path,
    find_git_root,
    resolve_config,
)
from rulepack.engine import Finding
from rulepack.lint import OutputFormat, StepResult, select_files
from rulepack.rules import find_user_rules
from rulepack.utils import TIMING_PREFIX, Settings

from .format import (
    POST_EDIT_CHAR_BUDGET,
    STOP_CHAR_BUDGET,
    ProjectScan,
    format_findings,
    format_project_label,
)
from .payload import HookPayload
from .policy import filter_scan_result
from .state import (
    ReconciledFindings,
    find_session_state_path,
    load_session_state,
    lock_session_states,
    reconcile_findings,
    save_session_state,
)


class HookScan(StepResult):
    files: set[str] = Field(description="Project-relative files selected by lint.")


def run_lint(*, root: Path, arguments: list[str], timeout: float) -> HookScan:
    command = [
        sys.executable,
        "-P",
        "-m",
        "rulepack.cli.lint",
        "--hook-scan",
        f"--{OutputFormat.JSON_DETAILS}",
        *arguments,
    ]
    # Files let a timed-out lint process return without waiting for a child's pipes.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        completed = subprocess.run(
            command,
            cwd=root,
            stdout=output,
            stderr=errors,
            timeout=timeout,
            check=False,
        )
        if completed.returncode:
            errors.seek(0)
            raise RuntimeError(errors.read().decode("utf-8", errors="replace").strip())
        if Settings.RULEPACK_TIMING_ENABLED:
            errors.seek(0)
            for line in errors.read().decode("utf-8", errors="replace").splitlines():
                if line.startswith(TIMING_PREFIX):
                    sys.stderr.write(line + "\n")
        output.seek(0)
        return HookScan.model_validate_json(output.read())


def resolve_hook_config(start: Path) -> ResolvedConfig | None:
    config = resolve_config(start=start)
    if config.values.hooks.enabled and (config.file or find_user_rules()):
        return config
    return None


def get_remaining_budget(config: ResolvedConfig, started: float) -> float:
    budget = config.values.hooks.timeout
    remaining = budget - (time.monotonic() - started)
    if remaining <= 0:
        raise subprocess.TimeoutExpired("rulepack lint", budget)
    return remaining


def lint_within_budget(
    *, config: ResolvedConfig, arguments: list[str], started: float
) -> HookScan:
    """Lint with what is left of the hook's time budget, which starts at `started`."""
    return run_lint(
        root=config.root,
        arguments=arguments,
        timeout=get_remaining_budget(config, started),
    )


class PreparedDelivery(ProjectScan):
    record: Callable[[list[Finding]], None] = Field(
        description="Save delivered occurrences."
    )


class TrackedProject(ProjectScan):
    scan: HookScan = Field(description="Scan with the files covered by lint.")
    path: Path = Field(description="Session state file.")
    root: Path = Field(description="Project root.")
    threshold: Severity = Field(description="Minimum severity to report.")
    deadline: float = Field(
        description="Monotonic deadline for acquiring the session lock."
    )

    def prepare_delivery(self) -> PreparedDelivery:
        state = load_session_state(self.path)

        def reconcile(findings: list[Finding]) -> ReconciledFindings:
            return reconcile_findings(
                state=state,
                findings=findings,
                root=self.root,
                scanned_files=self.scan.files,
                min_severity=self.threshold,
            )

        result = reconcile(self.scan.findings)
        visible = StepResult(ok=not result.new_findings, findings=result.new_findings)

        def record(omitted: list[Finding]) -> None:
            delivered = result
            if omitted:
                location = attrgetter(
                    "file",
                    "rule",
                    "message",
                    "line",
                    "column",
                    "end_line",
                    "end_column",
                )
                hidden = {location(item) for item in omitted}
                delivered = reconcile([
                    item for item in self.scan.findings if location(item) not in hidden
                ])
            save_session_state(path=self.path, state=delivered.state)

        return PreparedDelivery(project=self.project, scan=visible, record=record)


def scan_files(
    *,
    config: ResolvedConfig,
    arguments: list[str],
    session: str,
    started: float,
    min_severity: Severity,
) -> ProjectScan:
    scan = lint_within_budget(config=config, arguments=arguments, started=started)
    if (
        not session.strip()
        or scan.skipped
        or scan.messages
        or (not scan.ok and not scan.findings)
    ):
        return ProjectScan(scan=filter_scan_result(scan, min_severity=min_severity))
    path = find_session_state_path(root=config.root, session=session)
    return TrackedProject(
        scan=scan,
        path=path,
        root=config.root,
        threshold=min_severity,
        deadline=started + config.values.hooks.timeout,
    )


def report_pending_deliveries(
    *,
    pending: list[ProjectScan],
    include_notes: bool,
    event: str,
) -> list[str]:
    """Format the projects' new findings and record the ones the report showed."""
    command = "rulepack lint --json-details"
    if find_user_rules():
        command += " --personal-rules"
    if event == "stop":
        command += " --changed"
    tracked = [item for item in pending if isinstance(item, TrackedProject)]
    lock = (
        lock_session_states(
            tracked[0].path.parent,
            timeout=max(0.0, min(item.deadline for item in tracked) - time.monotonic()),
        )
        if tracked
        else nullcontext()
    )
    with lock:
        prepared = {item.project: item.prepare_delivery() for item in tracked}
        report = format_findings(
            scans=[prepared.get(item.project, item) for item in pending],
            include_notes=include_notes,
            char_budget=STOP_CHAR_BUDGET if event == "stop" else POST_EDIT_CHAR_BUDGET,
            retrieval_command=command,
        )
        for item in prepared.values():
            item.record(report.omitted.get(item.project, []))
        return report.lines


def scan_changed_files(
    *,
    directory: Path,
    session: str,
    started: float,
    min_severity: Severity | None = None,
) -> ProjectScan:
    """The changed files' findings not yet reported in this session."""
    config = resolve_hook_config(directory)
    if config is None or (config.git_root is None and config.file is None):
        return ProjectScan(scan=StepResult(ok=True))
    return scan_files(
        config=config,
        arguments=["--changed"],
        session=session,
        started=started,
        min_severity=min_severity or config.values.hooks.stop_severity,
    )


def group_paths_by_project(
    directory: Path, paths: list[Path]
) -> dict[Path, list[Path]]:
    """The edited paths inside the workspace, keyed by the project config's folder."""
    workspace = find_git_root(directory) or directory
    projects: dict[Path, list[Path]] = {}
    user_rules = find_user_rules()
    for path in paths:
        if not path.is_relative_to(workspace):
            continue
        git_root = find_git_root(path.parent)
        start = path.parent if git_root else directory
        config = find_config_path(start, git_root)
        if config and path.is_relative_to(config.parent):
            projects.setdefault(config.parent, []).append(path)
        elif config is None and user_rules:
            projects.setdefault(git_root or directory, []).append(path)
    return projects


def scan_edited_projects(
    *,
    payload: HookPayload,
    started: float,
    min_severity: Severity | None = None,
) -> Iterator[ProjectScan]:
    directory = payload.resolve_directory()
    projects = group_paths_by_project(directory, payload.list_edited_paths(directory))
    for root, paths in sorted(projects.items()):
        config = resolve_hook_config(root)
        if config is None:
            continue
        files = select_files(config, paths)
        if files:
            delivery = scan_files(
                config=config,
                arguments=["--files", *[str(path) for path in files]],
                session=payload.session_id,
                started=started,
                min_severity=min_severity or config.values.hooks.post_edit_severity,
            )
            if len(projects) > 1:
                delivery.project = format_project_label(
                    root=root, workspace=find_git_root(directory) or directory
                )
            yield delivery
