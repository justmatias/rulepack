import logging
import os
from pathlib import Path
from typing import assert_never

from rulepack.adapters.runtime import measure_phase
from rulepack.core.models.config import CHECKS_DIR_NAME, ResolvedConfig
from rulepack.core.models.lint import (
    ChangedSelection,
    EmptySelection,
    EngineError,
    ExplicitFiles,
    FileListTarget,
    FindingsLintResult,
    FindingsLintRun,
    FullRootTarget,
    FullScan,
    JsonScanFindings,
    LintRun,
    LintScanResult,
    ScanSelection,
    ScanTarget,
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
    TextLintResult,
    TextLintRun,
    judge_findings,
)
from rulepack.core.ports import SourceVcs, WorkspaceVcs
from rulepack.engine import AstGrepScan, ToolNotFoundError
from rulepack.rules import open_lint_sgconfig

logger = logging.getLogger(__name__)

NO_FILES_TO_SCAN = "no files to scan"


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
    *, run: FindingsLintRun, step: StepPassed | StepFailedFindings, vcs: WorkspaceVcs
) -> StepPassed | StepFailedFindings:
    """Drop the findings on unchanged lines, when the run has a base to compare."""
    base = run.changed_lines_base
    if base is None or isinstance(step, StepPassed):
        return step
    root = run.config.root
    changed = vcs.read_changed_lines(
        root=root, files=step.list_finding_files(root=root), base=base
    )
    return judge_findings(changed.keep_touched(step.findings, root=root))


def run_findings_step(
    *, run: FindingsLintRun, scan: AstGrepScan, vcs: WorkspaceVcs
) -> FindingsLintResult:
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
                step = keep_changed_lines(
                    run=run, step=judge_findings(findings), vcs=vcs
                )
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
) -> ScanTarget:
    match selection:
        case FullScan():
            return FullRootTarget(excludes=("/.git", *config.values.scan.exclude))
        case ExplicitFiles(files=files) | ChangedSelection(files=files):
            return FileListTarget(
                files=[os.path.relpath(path, config.root) for path in files]
            )
        case _ as unreachable:
            assert_never(unreachable)


def run_scan_step(
    *, run: LintRun, sgconfig: Path | None, vcs: WorkspaceVcs
) -> LintScanResult:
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
                return run_findings_step(run=run, scan=scan, vcs=vcs)
            case _ as unreachable:
                assert_never(unreachable)


def run_lint_scan(
    *,
    run: LintRun,
    workspace: WorkspaceVcs,
    sources: SourceVcs,
    user_rules: Path | None = None,
) -> LintScanResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    merged = open_lint_sgconfig(
        config=run.config, sources=sources, user_rules=user_rules
    )
    with merged as (sgconfig, selection):
        for check_id in sorted(selection.local_ids & selection.checks.keys()):
            logger.info("lint: the repo's check %s replaces the pack check", check_id)
        logger.info("lint: running scan")
        try:
            return run_scan_step(run=run, sgconfig=sgconfig, vcs=workspace)
        except ToolNotFoundError as error:
            logger.error("lint: scan: %s", error)
            step = StepFailedError(messages=[str(error)])
            return finish_without_scan(run, step=step)
