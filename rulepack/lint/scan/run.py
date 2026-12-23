import logging
import os
import sys
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, ConfigError
from rulepack.engine import (
    AstGrepScan,
    TextScanResult,
    ToolNotFoundError,
)
from rulepack.lint.models import LintError, StepResult
from rulepack.lint.selection import ScanSelection
from rulepack.rules import keep_scanned_files, open_lint_sgconfig
from rulepack.utils import measure_phase, write_to_stream

from .models import LintRun
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def write_scan_diagnostics(result: TextScanResult) -> None:
    write_to_stream(sys.stdout, result.stdout)
    write_to_stream(sys.stderr, result.stderr)


def run_scan_step(run: LintRun) -> StepResult:
    if run.selection.files is not None and not run.selection.files:
        return StepResult(ok=True, skipped="no changed files to scan")
    sgconfig = run.sgconfig
    if sgconfig is None:
        return StepResult(ok=True, skipped=f"no local checks in {CHECKS_DIR_NAME}/")
    files = run.selection.files
    relative_files = (
        [os.path.relpath(path, run.config.root) for path in files]
        if files is not None
        else None
    )
    excludes = ("/.git", *run.config.values.scan.exclude) if files is None else ()
    scan = AstGrepScan(
        root=run.config.root,
        sgconfig=sgconfig,
        files=relative_files,
        excludes=excludes,
    )
    with measure_phase("engine"):
        if not run.json_output:
            text_result = scan.run_text()
            write_scan_diagnostics(text_result)
            return StepResult(ok=text_result.ok)
        outcome = scan.run_json() if files is None else scan.run_json_inspected()
        if outcome is None:
            return StepResult(ok=True, skipped="no changed files to scan")
        return judge_scan(outcome)


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> StepResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    with open_lint_sgconfig(config=run.config, user_rules=user_rules) as opened:
        selection = run.selection
        # A targeted JSON scan inspects its files in the same ast-grep run.
        if selection.files is not None and not run.json_output:
            selection = ScanSelection(
                files=keep_scanned_files(
                    sgconfig=opened.path, root=run.config.root, files=selection.files
                )
            )
        filtered_run = run.model_copy(
            update={"sgconfig": opened.path, "selection": selection}
        )
        logger.info("lint: running scan")
        try:
            return run_scan_step(filtered_run)
        except (LintError, ConfigError, ToolNotFoundError) as error:
            logger.error("lint: scan: %s", error)
            return StepResult(ok=False, messages=[str(error)])
