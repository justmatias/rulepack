import logging
import os
from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.config import CHECKS_DIR_NAME, ResolvedConfig
from rulepack.engine import (
    AstGrepScan,
    EngineError,
    ScanOutcome,
    TextScanResult,
    ToolNotFoundError,
)
from rulepack.rules import open_lint_sgconfig
from rulepack.utils import StrictModel, measure_phase

from .models import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
    judge_findings,
)
from .selection import ScanSelection, read_changed_lines

logger = logging.getLogger(__name__)

NO_FILES_TO_SCAN = "no files to scan"


class LintRun(StrictModel):
    """Inputs for one lint scan."""

    config: ResolvedConfig
    json_output: bool = False
    changed_lines_only: bool = Field(
        default=False,
        description=(
            "Keep only findings on lines changed since the selection's diff base; "
            "scans in JSON mode."
        ),
    )
    selection: ScanSelection = Field(
        default_factory=ScanSelection,
        description="The files to scan; by default, all of them.",
    )


class LintScanResult(StrictModel):
    """One lint scan's outcome with the files it covered."""

    step: StepResult = Field(description="Whether the scan passed, and what it found.")
    selection: ScanSelection = Field(
        description="The files a rule applied to, or the full-scan marker."
    )
    report: TextScanResult | None = Field(
        default=None, description="ast-grep's own report, for text output."
    )


def judge_scan(outcome: ScanOutcome) -> StepResult:
    """Fail on an engine error or on any finding, at every severity."""
    if isinstance(outcome, EngineError):
        return StepFailedError(messages=outcome.messages)
    return judge_findings(outcome)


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
    if not run.changed_lines_only or diff_base is None:
        return step
    root = run.config.root
    match step:
        case StepFailedFindings(findings=findings):
            changed = read_changed_lines(
                root=root, files=step.list_finding_files(root=root), base=diff_base
            )
            return judge_findings(changed.keep_touched(findings, root=root))
        case StepPassed() | StepSkipped() | StepFailedError() | StepFailedReport():
            return step
        case _ as unreachable:
            assert_never(unreachable)


def run_json_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    result = scan.run_json()
    step: StepResult
    if result.outcome == [] and result.files == set():
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
    else:
        step = keep_changed_lines(run, step=judge_scan(result.outcome))
    selection = narrow_selection(run, result.files)
    return LintScanResult(step=step, selection=selection)


def run_text_step(run: LintRun, *, scan: AstGrepScan) -> LintScanResult:
    report = scan.run_text()
    selection = narrow_selection(run, report.files)
    step: StepResult
    if report.ok and report.files == set():
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
        return LintScanResult(step=step, selection=selection)
    step = StepPassed() if report.ok else StepFailedReport()
    return LintScanResult(step=step, selection=selection, report=report)


def run_scan_step(run: LintRun, *, sgconfig: Path | None) -> LintScanResult:
    """Scan the run's selection with `sgconfig`; None means there are no checks."""
    if run.selection.files is not None and not run.selection.files:
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
        return LintScanResult(step=step, selection=run.selection)
    if sgconfig is None:
        step = StepSkipped(reason=f"no local checks in {CHECKS_DIR_NAME}/")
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
    merged = open_lint_sgconfig(config=run.config, user_rules=user_rules)
    with merged as (sgconfig, selection):
        for check_id in sorted(selection.local_ids & selection.checks.keys()):
            logger.info("lint: the repo's check %s replaces the pack check", check_id)
        logger.info("lint: running scan")
        try:
            return run_scan_step(run, sgconfig=sgconfig)
        except ToolNotFoundError as error:
            logger.error("lint: scan: %s", error)
            step = StepFailedError(messages=[str(error)])
            return LintScanResult(step=step, selection=run.selection)
