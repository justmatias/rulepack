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

from .models import LintRun, LintScanResult
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def write_scan_diagnostics(result: TextScanResult) -> None:
    write_to_stream(sys.stdout, result.stdout)
    write_to_stream(sys.stderr, result.stderr)


def run_targeted_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    """Scan the selected files and narrow the selection to those a rule applies to."""
    inspected = scan.run_json_inspected()
    selection = run.selection
    if inspected.files is not None:
        selection = ScanSelection(
            files=[
                path
                for path in selection.files or []
                if Path(os.path.relpath(path, run.config.root)) in inspected.files
            ]
        )
        if inspected.outcome == [] and not inspected.files:
            step = StepResult(ok=True, skipped="no changed files to scan")
            return LintScanResult(step=step, selection=selection)
    return LintScanResult(step=judge_scan(inspected.outcome), selection=selection)


def run_scan_step(run: LintRun) -> LintScanResult:
    if run.selection.files is not None and not run.selection.files:
        step = StepResult(ok=True, skipped="no changed files to scan")
        return LintScanResult(step=step, selection=run.selection)
    sgconfig = run.sgconfig
    if sgconfig is None:
        step = StepResult(ok=True, skipped=f"no local checks in {CHECKS_DIR_NAME}/")
        return LintScanResult(step=step, selection=run.selection)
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
            step = StepResult(ok=text_result.ok)
        elif files is None:
            step = judge_scan(scan.run_json())
        else:
            return run_targeted_step(run, scan=scan)
        return LintScanResult(step=step, selection=run.selection)


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> LintScanResult:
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
            step = StepResult(ok=False, messages=[str(error)])
            return LintScanResult(step=step, selection=selection)
