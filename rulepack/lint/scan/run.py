import logging
import os
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, ConfigError
from rulepack.engine import AstGrepScan, ToolNotFoundError
from rulepack.lint.models import LintError, StepResult
from rulepack.lint.selection import ScanSelection
from rulepack.rules import open_lint_sgconfig
from rulepack.utils import measure_phase

from .models import LintRun, LintScanResult
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def narrow_selection(run: LintRun, files: set[Path] | None) -> ScanSelection:
    """The selected files that a rule applies to, or the selection as it is."""
    if files is None or run.selection.files is None:
        return run.selection
    return ScanSelection(
        files=[
            path
            for path in run.selection.files
            if Path(os.path.relpath(path, run.config.root)) in files
        ]
    )


def run_json_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    if run.selection.files is None:
        step = judge_scan(scan.run_json())
        return LintScanResult(step=step, selection=run.selection)
    inspected = scan.run_json_inspected()
    if inspected.outcome == [] and inspected.files == set():
        step = StepResult(ok=True, skipped="no changed files to scan")
    else:
        step = judge_scan(inspected.outcome)
    selection = narrow_selection(run, inspected.files)
    return LintScanResult(step=step, selection=selection)


def run_text_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    report = scan.run_text()
    selection = narrow_selection(run, report.files)
    if report.ok and report.files == set():
        step = StepResult(ok=True, skipped="no changed files to scan")
        return LintScanResult(step=step, selection=selection)
    step = StepResult(ok=report.ok)
    return LintScanResult(step=step, selection=selection, report=report)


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
    run_step = run_json_step if run.json_output else run_text_step
    with measure_phase("engine"):
        return run_step(run, scan=scan)


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> LintScanResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    with open_lint_sgconfig(config=run.config, user_rules=user_rules) as opened:
        filtered_run = run.model_copy(update={"sgconfig": opened.path})
        logger.info("lint: running scan")
        try:
            return run_scan_step(filtered_run)
        except (LintError, ConfigError, ToolNotFoundError) as error:
            logger.error("lint: scan: %s", error)
            step = StepResult(ok=False, messages=[str(error)])
            return LintScanResult(step=step, selection=run.selection)
