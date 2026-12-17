import contextlib
import logging
import os
import sys
import tempfile
from pathlib import Path

from rulepack.config import ConfigError
from rulepack.engine import (
    EMPTY_SARIF_DOCUMENT,
    TextScanResult,
    ToolNotFoundError,
    run_json_scan,
    run_sarif_scan,
    run_text_scan,
    write_sarif_report,
)
from rulepack.rules import open_lint_sgconfig
from rulepack.utils import measure_phase

from .changed_files import read_blobs
from .models import LintError, LintRun, StepResult
from .sarif import (
    finish_sarif_scan,
    remove_stale_sarif_report,
    validate_sarif_destination,
)
from .steps import (
    describe_missing_local_checks,
    write_to_stream,
)
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def write_scan_diagnostics(result: TextScanResult) -> None:
    write_to_stream(sys.stdout, result.stdout)
    write_to_stream(sys.stderr, result.stderr)


def write_staged_snapshot(run: LintRun, directory: Path) -> Path:
    git_root = run.config.git_root
    assert git_root is not None
    contents = read_blobs(git_root, list(run.selection.staged_blobs.values()))
    for path, content in zip(run.selection.staged_blobs, contents, strict=True):
        target = directory / path.relative_to(git_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    scan_root = directory / run.config.root.relative_to(git_root)
    scan_root.mkdir(parents=True, exist_ok=True)
    return scan_root


def skip_scan_step(run: LintRun, reason: str) -> StepResult:
    """Skip the scan, still leaving an empty report for the CI upload."""
    if run.sarif_path is not None:
        write_sarif_report(run.sarif_path, EMPTY_SARIF_DOCUMENT)
    return StepResult(ok=True, skipped=reason)


def run_scan_step(run: LintRun) -> StepResult:
    if run.selection.files is not None and not run.selection.files:
        return skip_scan_step(run, "no changed files to scan")
    sgconfig = run.sgconfig
    if sgconfig is None:
        return skip_scan_step(run, describe_missing_local_checks(run))
    files = run.selection.files
    relative_files = (
        [os.path.relpath(path, run.config.root) for path in files]
        if files is not None
        else None
    )
    excludes = ("/.git", *run.config.values.scan.exclude) if files is None else ()
    with contextlib.ExitStack() as stack:
        scan_root = run.config.root
        if run.selection.staged_blobs:
            directory = stack.enter_context(tempfile.TemporaryDirectory())
            scan_root = write_staged_snapshot(run, Path(directory))
        with measure_phase("engine"):
            if run.sarif_path is not None:
                step = finish_sarif_scan(
                    run_sarif_scan(
                        root=scan_root,
                        sgconfig=sgconfig,
                        files=relative_files,
                        excludes=excludes,
                    ),
                    run.sarif_path,
                )
            elif run.json_output:
                step = judge_scan(
                    run_json_scan(
                        root=scan_root,
                        sgconfig=sgconfig,
                        files=relative_files,
                        excludes=excludes,
                    )
                )
            else:
                text_result = run_text_scan(
                    root=scan_root,
                    sgconfig=sgconfig,
                    files=relative_files,
                    excludes=excludes,
                )
                write_scan_diagnostics(text_result)
                step = StepResult(ok=text_result.ok)
    return step


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> StepResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    if run.sarif_path is not None:
        validate_sarif_destination(
            destination=run.sarif_path, run=run, user_rules=user_rules
        )
        remove_stale_sarif_report(run.sarif_path)
    with open_lint_sgconfig(config=run.config, user_rules=user_rules) as opened:
        logger.info("lint: running scan")
        try:
            return run_scan_step(run.model_copy(update={"sgconfig": opened.path}))
        except (LintError, ConfigError, ToolNotFoundError) as error:
            logger.error("lint: scan: %s", error)
            return StepResult(ok=False, messages=[str(error)])
