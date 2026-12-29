import logging
import os
from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.adapters.runtime import measure_phase
from rulepack.config import CHECKS_DIR_NAME, ResolvedConfig
from rulepack.core.shared import StrictModel
from rulepack.engine import (
    AstGrepScan,
    EngineError,
    FileListTarget,
    FullRootTarget,
    JsonScanFindings,
    TextScanResult,
    ToolNotFoundError,
)
from rulepack.rules import open_lint_sgconfig

from .models import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
    judge_findings,
)
from .selection import (
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    FullScan,
    ScanSelection,
    read_changed_lines,
)

logger = logging.getLogger(__name__)

NO_FILES_TO_SCAN = "no files to scan"


class BaseLintRun(StrictModel):
    """Inputs every lint scan takes."""

    config: ResolvedConfig
    selection: ScanSelection = Field(
        default_factory=FullScan,
        description="The files to scan; by default, all of them.",
    )


class TextLintRun(BaseLintRun):
    """A scan that keeps ast-grep's own report."""


class FindingsLintRun(BaseLintRun):
    """A scan that collects findings, in ast-grep's JSON mode."""

    changed_lines_base: str | None = Field(
        default=None,
        description=(
            "Keep only findings on lines changed since this commit; None keeps all."
        ),
    )


type LintRun = TextLintRun | FindingsLintRun


class BaseLintResult(StrictModel):
    """One lint scan's outcome with the files it covered."""

    step: StepResult = Field(description="Whether the scan passed, and what it found.")
    selection: ScanSelection = Field(
        description="The files a rule applied to, or the full-scan marker."
    )


class TextLintResult(BaseLintResult):
    """The outcome of a `TextLintRun`."""

    report: TextScanResult | None = Field(
        default=None, description="ast-grep's own report, when there is one to print."
    )


class FindingsLintResult(BaseLintResult):
    """The outcome of a `FindingsLintRun`."""


type LintScanResult = TextLintResult | FindingsLintResult


def finish_without_scan(run: LintRun, *, step: StepResult) -> LintScanResult:
    """The result of the run's kind when ast-grep did not scan."""
    match run:
        case TextLintRun():
            return TextLintResult(step=step, selection=run.selection)
        case FindingsLintRun():
            return FindingsLintResult(step=step, selection=run.selection)
        case _ as unreachable:
            assert_never(unreachable)


def narrow_selection(run: LintRun, applicable: set[Path] | None) -> ScanSelection:
    """The selected files that a rule applies to, or the selection as it is."""
    selection = run.selection
    match selection:
        case ExplicitFiles(files=files) | ChangedSelection(files=files) if (
            applicable is not None
        ):
            kept = [
                path
                for path in files
                if Path(os.path.relpath(path, run.config.root)) in applicable
            ]
            if not kept:
                return EmptySelection()
            return selection.model_copy(update={"files": kept})
        case FullScan() | EmptySelection() | ExplicitFiles() | ChangedSelection():
            return selection
        case _ as unreachable:
            assert_never(unreachable)


def keep_changed_lines(
    run: FindingsLintRun, *, step: StepPassed | StepFailedFindings
) -> StepPassed | StepFailedFindings:
    """Drop the findings on unchanged lines, when the run has a base to compare."""
    base = run.changed_lines_base
    if base is None or isinstance(step, StepPassed):
        return step
    root = run.config.root
    changed = read_changed_lines(
        root=root, files=step.list_finding_files(root=root), base=base
    )
    return judge_findings(changed.keep_touched(step.findings, root=root))


def run_findings_step(run: FindingsLintRun, *, scan: AstGrepScan) -> FindingsLintResult:
    """Fail on an engine error or on any finding, at every severity."""
    result = scan.run_json()
    step: StepResult
    match result:
        case EngineError(messages=messages):
            step = StepFailedError(messages=messages)
            return FindingsLintResult(step=step, selection=run.selection)
        case JsonScanFindings(findings=findings, files=files):
            if not findings and files == set():
                step = StepSkipped(reason=NO_FILES_TO_SCAN)
            else:
                step = keep_changed_lines(run, step=judge_findings(findings))
            selection = narrow_selection(run, files)
            return FindingsLintResult(step=step, selection=selection)
        case _ as unreachable:
            assert_never(unreachable)


def run_text_step(run: TextLintRun, *, scan: AstGrepScan) -> TextLintResult:
    report = scan.run_text()
    selection = narrow_selection(run, report.files)
    step: StepResult
    if report.ok and report.files == set():
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
        return TextLintResult(step=step, selection=selection)
    step = StepPassed() if report.ok else StepFailedReport()
    return TextLintResult(step=step, selection=selection, report=report)


def build_scan_target(
    config: ResolvedConfig,
    *,
    selection: FullScan | ExplicitFiles | ChangedSelection,
) -> FullRootTarget | FileListTarget:
    match selection:
        case FullScan():
            return FullRootTarget(excludes=("/.git", *config.values.scan.exclude))
        case ExplicitFiles(files=files) | ChangedSelection(files=files):
            return FileListTarget(
                files=[os.path.relpath(path, config.root) for path in files]
            )
        case _ as unreachable:
            assert_never(unreachable)


def run_scan_step(run: LintRun, *, sgconfig: Path | None) -> LintScanResult:
    """Scan the run's selection with `sgconfig`; None means there are no checks."""
    selection = run.selection
    if isinstance(selection, EmptySelection):
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
        return finish_without_scan(run, step=step)
    if sgconfig is None:
        step = StepSkipped(reason=f"no local checks in {CHECKS_DIR_NAME}/")
        return finish_without_scan(run, step=step)
    target = build_scan_target(run.config, selection=selection)
    scan = AstGrepScan(root=run.config.root, sgconfig=sgconfig, target=target)
    with measure_phase("engine"):
        match run:
            case TextLintRun():
                return run_text_step(run, scan=scan)
            case FindingsLintRun():
                return run_findings_step(run, scan=scan)
            case _ as unreachable:
                assert_never(unreachable)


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
            return finish_without_scan(run, step=step)
