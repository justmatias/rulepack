import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable, Iterator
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
from rulepack.utils import TIMING_PREFIX, load_settings

from .payload import HookPayload
from .policy import filter_scan_result
from .state import (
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
        if load_settings().RULEPACK_TIMING_ENABLED:
            errors.seek(0)
            for line in errors.read().decode("utf-8", errors="replace").splitlines():
                if line.startswith(TIMING_PREFIX):
                    sys.stderr.write(line + "\n")
        output.seek(0)
        return HookScan.model_validate_json(output.read())


def format_finding(finding: Finding) -> str:
    location = (
        f"{finding.file}:{finding.line}:{finding.column}"
        f"-{finding.end_line}:{finding.end_column}"
    )
    return f"{location}: {finding.rule}: {finding.message}"


def list_rule_notes(findings: Iterable[Finding]) -> list[str]:
    """One note per rule ID, taken from the first finding that carries one."""
    notes: dict[str, str] = {}
    for finding in findings:
        if finding.rule and finding.note:
            notes.setdefault(finding.rule, finding.note)
    return [f"{rule} note: {note}" for rule, note in sorted(notes.items())]


def format_findings(scans: Iterable[StepResult], *, include_notes: bool) -> list[str]:
    """Each failed project's distinct findings, then the rule notes if requested."""
    failed_scans = [scan for scan in scans if not scan.ok]
    lines = [
        line
        for scan in failed_scans
        for line in sorted(
            {*scan.messages, *(format_finding(finding) for finding in scan.findings)}
            or {"scan failed"}
        )
    ]
    if include_notes:
        lines += list_rule_notes(
            finding for scan in failed_scans for finding in scan.findings
        )
    return lines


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


def scan_files(
    *,
    config: ResolvedConfig,
    arguments: list[str],
    session: str,
    started: float,
    min_severity: Severity,
) -> StepResult:
    scan = lint_within_budget(config=config, arguments=arguments, started=started)
    if (
        not session.strip()
        or scan.skipped
        or scan.messages
        or (not scan.ok and not scan.findings)
    ):
        return filter_scan_result(scan, min_severity=min_severity)
    path = find_session_state_path(root=config.root, session=session)
    with lock_session_states(
        path.parent, timeout=get_remaining_budget(config, started)
    ):
        result = reconcile_findings(
            state=load_session_state(path),
            findings=scan.findings,
            root=config.root,
            scanned_files=scan.files,
            min_severity=min_severity,
        )
        save_session_state(path=path, state=result.state)
    return StepResult(ok=not result.new_findings, findings=result.new_findings)


def scan_changed_files(
    *,
    directory: Path,
    session: str,
    started: float,
    min_severity: Severity | None = None,
) -> StepResult:
    """The changed files' findings not yet reported in this session."""
    config = resolve_hook_config(directory)
    if config is None or (config.git_root is None and config.file is None):
        return StepResult(ok=True)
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
) -> Iterator[StepResult]:
    directory = payload.resolve_directory()
    projects = group_paths_by_project(directory, payload.list_edited_paths(directory))
    for root, paths in projects.items():
        config = resolve_hook_config(root)
        if config is None:
            continue
        files = select_files(config, paths)
        if files:
            yield scan_files(
                config=config,
                arguments=["--files", *[str(path) for path in files]],
                session=payload.session_id,
                started=started,
                min_severity=min_severity or config.values.hooks.post_edit_severity,
            )
