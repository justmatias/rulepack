import argparse
import hashlib
import json
import logging
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from enum import IntEnum
from pathlib import Path

from pydantic import TypeAdapter

from rulepack.config import (
    ConfigError,
    ResolvedConfig,
    find_config_path,
    find_git_root,
    resolve_config,
)
from rulepack.engine import Finding
from rulepack.lint import OutputFormat, StepResult, select_files
from rulepack.utils import (
    TIMING_PREFIX,
    configure_timings,
    timings_enabled,
    write_text_atomically,
)

from .payload import HookPayload
from .scan import find_user_rules

logger = logging.getLogger(__name__)


class HookExit(IntEnum):
    QUIET = 0
    # Agents show a hook's stderr to the model when it exits 2.
    REPORT = 2


def run_lint(*, root: Path, arguments: list[str], timeout: float) -> StepResult:
    command = [
        sys.executable,
        "-P",
        "-m",
        "rulepack.hook.scan",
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
        if timings_enabled():
            errors.seek(0)
            for line in errors.read().decode("utf-8", errors="replace").splitlines():
                if line.startswith(TIMING_PREFIX):
                    sys.stderr.write(line + "\n")
        output.seek(0)
        results = TypeAdapter(dict[str, StepResult]).validate_json(output.read())
        return results["scan"]


def format_finding(finding: Finding | str) -> str:
    if isinstance(finding, str):
        return finding
    location = (
        f"{finding.file}:{finding.line}:{finding.column}"
        f"-{finding.end_line}:{finding.end_column}"
    )
    return f"{location}: {finding.rule}: {finding.message}"


def list_rule_notes(findings: Iterable[Finding | str]) -> list[str]:
    """One note per rule ID, taken from the first finding that carries one."""
    notes: dict[str, str] = {}
    for finding in findings:
        if isinstance(finding, Finding) and finding.rule and finding.note:
            notes.setdefault(finding.rule, finding.note)
    return [f"{rule} note: {note}" for rule, note in sorted(notes.items())]


def format_findings(scans: Iterable[StepResult], *, include_notes: bool) -> list[str]:
    """Each failed project's distinct findings, then the rule notes if requested."""
    failed_findings: list[list[Finding | str]] = [
        scan.findings or ["scan failed"] for scan in scans if not scan.ok
    ]
    lines = [
        line
        for findings in failed_findings
        for line in sorted({format_finding(finding) for finding in findings})
    ]
    if include_notes:
        lines += list_rule_notes(
            finding for findings in failed_findings for finding in findings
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


def scan_edited_files(*, root: Path, edited: list[Path], started: float) -> StepResult:
    config = resolve_hook_config(root)
    if config is None:
        return StepResult(ok=True)
    files = select_files(config, edited)
    if not files:
        return StepResult(ok=True)
    arguments = ["--files", *[str(path) for path in files], "--only", "scan"]
    return lint_within_budget(config=config, arguments=arguments, started=started)


def find_stop_marker_path(root: Path, session: str) -> Path:
    """The temp file that holds the digest of the findings a session's stop reported."""
    key = hashlib.sha256(json.dumps([str(root), session]).encode()).hexdigest()
    return Path(tempfile.gettempdir()) / f"rulepack-stop-{key}"


def find_new_stop_findings(
    *, directory: Path, session: str, started: float, include_notes: bool
) -> list[str]:
    """The changed files' findings, unless this session's last stop reported them."""
    config = resolve_hook_config(directory)
    if config is None or (config.git_root is None and config.file is None):
        return []
    scan = lint_within_budget(
        config=config, arguments=["--changed", "--only", "scan"], started=started
    )
    findings = format_findings([scan], include_notes=include_notes)
    marker = find_stop_marker_path(config.root, session)
    if not findings:
        marker.unlink(missing_ok=True)
        return []
    digest = hashlib.sha256(json.dumps(findings).encode()).hexdigest()
    if marker.is_file() and marker.read_bytes() == digest.encode():
        return []
    write_text_atomically(marker, digest)
    return findings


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
    *, payload: HookPayload, started: float, include_notes: bool
) -> list[str]:
    directory = payload.resolve_directory()
    projects = group_paths_by_project(directory, payload.list_edited_paths(directory))
    return format_findings(
        (
            scan_edited_files(root=root, edited=paths, started=started)
            for root, paths in projects.items()
        ),
        include_notes=include_notes,
    )


@configure_timings()
def main(argv: list[str] | None = None) -> int:
    """Write the event's findings to stderr; a check that cannot run stays quiet."""
    started = time.monotonic()
    parser = argparse.ArgumentParser(
        prog="rulepack hook", description="Run checks for agent edits and stops."
    )
    parser.add_argument("event", choices=("post-edit", "stop"))
    parser.add_argument("--notes", action="store_true", help="Show bounded rule notes.")
    arguments = parser.parse_args(argv)
    try:
        payload = HookPayload.model_validate_json(sys.stdin.read())
        if arguments.event == "post-edit":
            findings = find_post_edit_findings(
                payload=payload, started=started, include_notes=arguments.notes
            )
        else:
            findings = find_new_stop_findings(
                directory=payload.resolve_directory(),
                session=payload.session_id,
                started=started,
                include_notes=arguments.notes,
            )
    except subprocess.TimeoutExpired:
        logger.warning("rulepack hook: timed out (time budget exhausted)")
        return HookExit.QUIET
    except (ConfigError, OSError, RuntimeError, ValueError) as error:
        logger.warning("rulepack hook: %s", error)
        return HookExit.QUIET
    if not findings:
        return HookExit.QUIET
    sys.stderr.write("\n".join(findings) + "\n")
    return HookExit.REPORT
