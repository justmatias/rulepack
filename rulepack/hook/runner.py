import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

from pydantic import TypeAdapter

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

from .payload import HookPayload
from .policy import filter_scan_result
from .state import (
    find_session_state_path,
    load_session_state,
    normalize_file_key,
    reconcile_findings,
    save_session_state,
)


def run_lint(*, root: Path, arguments: list[str], timeout: float) -> StepResult:
    command = [
        sys.executable,
        "-P",
        "-m",
        "rulepack.cli.lint",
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
        # `rulepack lint` exits 1 when a check fails, and higher when it cannot run.
        if completed.returncode > 1:
            errors.seek(0)
            raise RuntimeError(errors.read().decode("utf-8", errors="replace").strip())
        if Settings.RULEPACK_TIMING_ENABLED:
            errors.seek(0)
            for line in errors.read().decode("utf-8", errors="replace").splitlines():
                if line.startswith(TIMING_PREFIX):
                    sys.stderr.write(line + "\n")
        output.seek(0)
        results = TypeAdapter(dict[str, StepResult]).validate_json(output.read())
        return results["scan"]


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


def lint_within_budget(
    *, config: ResolvedConfig, arguments: list[str], started: float
) -> StepResult:
    """Lint with what is left of the hook's time budget, which starts at `started`."""
    budget = config.values.hooks.timeout
    remaining = budget - (time.monotonic() - started)
    if remaining <= 0:
        raise subprocess.TimeoutExpired("rulepack lint", budget)
    return run_lint(root=config.root, arguments=arguments, timeout=remaining)


def deduplicate_scan(
    *,
    root: Path,
    session: str,
    scan: StepResult,
    scanned_files: set[str] | None,
) -> StepResult:
    """Suppress findings already reported in this session and reconcile scanned files."""
    if not session.strip() or scan.messages or (not scan.ok and not scan.findings):
        return scan
    state_path = find_session_state_path(root=root, session=session)
    state = load_session_state(state_path)
    reconciled = reconcile_findings(
        state=state,
        findings=scan.findings,
        root=root,
        scanned_files=scanned_files,
    )
    save_session_state(path=state_path, state=reconciled.state)
    return StepResult(ok=not reconciled.new_findings, findings=reconciled.new_findings)


def scan_edited_files(
    *,
    root: Path,
    edited: list[Path],
    session: str,
    started: float,
    min_severity: Severity | None = None,
) -> StepResult:
    config = resolve_hook_config(root)
    if config is None:
        return StepResult(ok=True)
    files = select_files(config, edited)
    if not files:
        return StepResult(ok=True)
    arguments = ["--files", *[str(path) for path in files]]
    scan = lint_within_budget(config=config, arguments=arguments, started=started)
    filtered = filter_scan_result(
        scan, min_severity=min_severity or config.values.hooks.post_edit_severity
    )
    scanned_files = {normalize_file_key(path, root=config.root) for path in files}
    return deduplicate_scan(
        root=config.root,
        session=session,
        scan=filtered,
        scanned_files=scanned_files,
    )


def find_new_stop_findings(
    *,
    directory: Path,
    session: str,
    started: float,
    include_notes: bool,
    min_severity: Severity | None = None,
) -> list[str]:
    """The changed files' findings not yet reported in this session."""
    config = resolve_hook_config(directory)
    if config is None or (config.git_root is None and config.file is None):
        return []
    scan = lint_within_budget(config=config, arguments=["--changed"], started=started)
    filtered = filter_scan_result(
        scan, min_severity=min_severity or config.values.hooks.stop_severity
    )
    deduplicated = deduplicate_scan(
        root=config.root,
        session=session,
        scan=filtered,
        scanned_files=None,
    )
    return format_findings([deduplicated], include_notes=include_notes)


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


def find_post_edit_findings(
    *,
    payload: HookPayload,
    started: float,
    include_notes: bool,
    min_severity: Severity | None = None,
) -> list[str]:
    directory = payload.resolve_directory()
    projects = group_paths_by_project(directory, payload.list_edited_paths(directory))
    return format_findings(
        (
            scan_edited_files(
                root=root,
                edited=paths,
                session=payload.session_id,
                started=started,
                min_severity=min_severity,
            )
            for root, paths in projects.items()
        ),
        include_notes=include_notes,
    )
