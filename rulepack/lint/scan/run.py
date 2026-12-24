import logging
import os
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME
from rulepack.engine import AstGrepScan, ToolNotFoundError
from rulepack.lint.models import StepResult
from rulepack.lint.selection import ScanSelection, read_changed_lines
from rulepack.rules import open_lint_sgconfig
from rulepack.utils import measure_phase

from .models import LintRun, LintScanResult
from .verdict import judge_scan

logger = logging.getLogger(__name__)

NO_FILES_TO_SCAN = "no files to scan"


def narrow_selection(run: LintRun, files: set[Path] | None) -> ScanSelection:
    """The selected files that a rule applies to, or the selection as it is."""
    if files is None or run.selection.files is None:
        return run.selection
    applicable = [
        path
        for path in run.selection.files
        if Path(os.path.relpath(path, run.config.root)) in files
    ]
    return run.selection.model_copy(update={"files": applicable})


def keep_changed_lines(run: LintRun, *, step: StepResult) -> StepResult:
    """Drop the findings on unchanged lines, when the run asks and Git can say."""
    diff_base = run.selection.diff_base
    # An engine error has no findings; filtering would turn its `ok` back on.
    if not run.changed_lines_only or diff_base is None or not step.findings:
        return step
    root = run.config.root
    changed = read_changed_lines(
        root=root, files=step.list_finding_files(root=root), base=diff_base
    )
    return changed.keep_touched(step, root=root)


def run_json_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    result = scan.run_json()
    if result.outcome == [] and result.files == set():
        step = StepResult(ok=True, skipped=NO_FILES_TO_SCAN)
    else:
        step = keep_changed_lines(run, step=judge_scan(result.outcome))
    selection = narrow_selection(run, result.files)
    return LintScanResult(step=step, selection=selection)


def run_text_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    report = scan.run_text()
    selection = narrow_selection(run, report.files)
    if report.ok and report.files == set():
        step = StepResult(ok=True, skipped=NO_FILES_TO_SCAN)
        return LintScanResult(step=step, selection=selection)
    step = StepResult(ok=report.ok)
    return LintScanResult(step=step, selection=selection, report=report)


def run_scan_step(run: LintRun, *, sgconfig: Path | None) -> LintScanResult:
    """Scan the run's selection with `sgconfig`; None means there are no checks."""
    if run.selection.files is not None and not run.selection.files:
        step = StepResult(ok=True, skipped=NO_FILES_TO_SCAN)
        return LintScanResult(step=step, selection=run.selection)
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
    needs_findings = run.json_output or run.changed_lines_only
    run_step = run_json_step if needs_findings else run_text_step
    with measure_phase("engine"):
        return run_step(run, scan=scan)


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> LintScanResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    with open_lint_sgconfig(config=run.config, user_rules=user_rules) as opened:
        selection = opened.selection
        for check_id in sorted(selection.local_ids & selection.checks.keys()):
            logger.info("lint: the repo's check %s replaces the pack check", check_id)
        logger.info("lint: running scan")
        try:
            return run_scan_step(run, sgconfig=opened.path)
        except ToolNotFoundError as error:
            logger.error("lint: scan: %s", error)
            step = StepResult(ok=False, messages=[str(error)])
            return LintScanResult(step=step, selection=run.selection)
