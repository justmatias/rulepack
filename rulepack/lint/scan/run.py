import logging
import os
import sys
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, ConfigError
from rulepack.engine import (
    EMPTY_SARIF_DOCUMENT,
    TextScanResult,
    ToolNotFoundError,
    run_json_scan,
    run_sarif_scan,
    run_text_scan,
    write_sarif_report,
)
from rulepack.lint.models import LintError, StepResult
from rulepack.lint.selection import ScanSelection
from rulepack.rules import keep_scanned_files, open_lint_sgconfig
from rulepack.utils import measure_phase, write_to_stream

from .models import LintRun
from .sarif import (
    finish_sarif_scan,
    remove_stale_sarif_report,
    validate_sarif_destination,
)
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def write_scan_diagnostics(result: TextScanResult) -> None:
    write_to_stream(sys.stdout, result.stdout)
    write_to_stream(sys.stderr, result.stderr)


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
        return skip_scan_step(run, f"no local checks in {CHECKS_DIR_NAME}/")
    files = run.selection.files
    relative_files = (
        [os.path.relpath(path, run.config.root) for path in files]
        if files is not None
        else None
    )
    excludes = ("/.git", *run.config.values.scan.exclude) if files is None else ()
    with measure_phase("engine"):
        if run.sarif_path is not None:
            step = finish_sarif_scan(
                run_sarif_scan(
                    root=run.config.root,
                    sgconfig=sgconfig,
                    files=relative_files,
                    excludes=excludes,
                ),
                run.sarif_path,
            )
        elif run.json_output:
            step = judge_scan(
                run_json_scan(
                    root=run.config.root,
                    sgconfig=sgconfig,
                    files=relative_files,
                    excludes=excludes,
                )
            )
        else:
            text_result = run_text_scan(
                root=run.config.root,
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
        # Clear a prior report before packs load so an open failure leaves none.
        # Skip the selected-file check until after rule-language filtering.
        validate_sarif_destination(
            destination=run.sarif_path,
            run=run.model_copy(update={"selection": ScanSelection()}),
            user_rules=user_rules,
        )
        remove_stale_sarif_report(run.sarif_path)
    with open_lint_sgconfig(config=run.config, user_rules=user_rules) as opened:
        selection = run.selection
        if selection.files is not None:
            selection = ScanSelection(
                files=keep_scanned_files(
                    sgconfig=opened.path, root=run.config.root, files=selection.files
                )
            )
        filtered_run = run.model_copy(
            update={"sgconfig": opened.path, "selection": selection}
        )
        if filtered_run.sarif_path is not None:
            validate_sarif_destination(
                destination=filtered_run.sarif_path,
                run=filtered_run,
                user_rules=user_rules,
            )
        logger.info("lint: running scan")
        try:
            return run_scan_step(filtered_run)
        except (LintError, ConfigError, ToolNotFoundError) as error:
            logger.error("lint: scan: %s", error)
            return StepResult(ok=False, messages=[str(error)])
