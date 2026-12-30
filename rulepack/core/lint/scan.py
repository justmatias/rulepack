import logging
from pathlib import Path
from typing import assert_never, overload

from rulepack.core.errors import ToolNotFoundError
from rulepack.core.models.config import CHECKS_DIR_NAME, ResolvedConfig
from rulepack.core.models.lint import (
    ChangedSelection,
    EmptySelection,
    EngineError,
    ExplicitFiles,
    FileListTarget,
    FindingsLintResult,
    FindingsLintRun,
    FindingsStepResult,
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
    StepSkipped,
    TextLintResult,
    TextLintRun,
    TextStepResult,
    judge_findings,
)
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import (
    LintDeps,
    PreparedScanner,
    WorkspaceVcs,
)
from rulepack.core.rules import open_lint_scanner

logger = logging.getLogger(__name__)

NO_FILES_TO_SCAN = "no files to scan"


def finish_without_scan(
    run: LintRun, *, step: StepSkipped | StepFailedError
) -> LintScanResult:
    match run:
        case TextLintRun():
            return TextLintResult(step=step, selection=run.selection)
        case FindingsLintRun():
            return FindingsLintResult(step=step, selection=run.selection)
        case _ as unreachable:
            assert_never(unreachable)


def to_scan_path(path: Path, *, root: Path) -> Path:
    try:
        return path.relative_to(root, walk_up=True)
    except ValueError:
        # A file on a different Windows drive has no relative path.
        return path


def narrow_selection(run: LintRun, applicable: set[Path] | None) -> ScanSelection:
    selection = run.selection
    match selection:
        case ExplicitFiles(files=files) | ChangedSelection(files=files) if (
            applicable is not None
        ):
            kept = [
                path
                for path in files
                if to_scan_path(path, root=run.config.root) in applicable
            ]
            if not kept:
                return EmptySelection()
            return selection.model_copy(update={"files": kept})
        case FullScan() | EmptySelection() | ExplicitFiles() | ChangedSelection():
            return selection
        case _ as unreachable:
            assert_never(unreachable)


def keep_changed_lines(
    *, root: Path, base: str, step: StepPassed | StepFailedFindings, vcs: WorkspaceVcs
) -> StepPassed | StepFailedFindings:
    if isinstance(step, StepPassed):
        return step
    changed = vcs.read_changed_lines(
        root=root, files=step.list_finding_files(root=root), base=base
    )
    return judge_findings(changed.keep_touched(step.findings, root=root))


def run_findings_step(
    *,
    run: FindingsLintRun,
    scanner: PreparedScanner,
    target: ScanTarget,
    vcs: WorkspaceVcs,
) -> FindingsLintResult:
    result = scanner.scan_json(root=run.config.root, target=target)
    step: FindingsStepResult
    match result:
        case EngineError(messages=messages):
            step = StepFailedError(messages=messages)
            return FindingsLintResult(step=step, selection=run.selection)
        case JsonScanFindings(findings=findings, files=files):
            if not findings and files == set():
                step = StepSkipped(reason=NO_FILES_TO_SCAN)
            else:
                step = judge_findings(findings)
                if (base := run.changed_lines_base) is not None:
                    step = keep_changed_lines(
                        root=run.config.root, base=base, step=step, vcs=vcs
                    )
            selection = narrow_selection(run, files)
            return FindingsLintResult(step=step, selection=selection)
        case _ as unreachable:
            assert_never(unreachable)


def run_text_step(
    *, run: TextLintRun, scanner: PreparedScanner, target: ScanTarget
) -> TextLintResult:
    report = scanner.scan_text(root=run.config.root, target=target)
    selection = narrow_selection(run, report.files)
    step: TextStepResult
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
                files=[str(to_scan_path(path, root=config.root)) for path in files]
            )
        case _ as unreachable:
            assert_never(unreachable)


def run_scan_step(
    *, run: LintRun, scanner: PreparedScanner | None, deps: LintDeps
) -> LintScanResult:
    selection = run.selection
    if isinstance(selection, EmptySelection):
        step = StepSkipped(reason=NO_FILES_TO_SCAN)
        return finish_without_scan(run, step=step)
    if scanner is None:
        step = StepSkipped(reason=f"no local checks in {CHECKS_DIR_NAME}/")
        return finish_without_scan(run, step=step)
    target = build_scan_target(run.config, selection=selection)
    with deps.observe_phase("engine"):
        match run:
            case TextLintRun():
                return run_text_step(run=run, scanner=scanner, target=target)
            case FindingsLintRun():
                return run_findings_step(
                    run=run, scanner=scanner, target=target, vcs=deps.vcs
                )
            case _ as unreachable:
                assert_never(unreachable)


@overload
def run_lint_scan(
    *, run: FindingsLintRun, deps: LintDeps, user_rules: Path | None = None
) -> FindingsLintResult: ...


@overload
def run_lint_scan(
    *, run: LintRun, deps: LintDeps, user_rules: Path | None = None
) -> LintScanResult: ...


def run_lint_scan(
    *, run: LintRun, deps: LintDeps, user_rules: Path | None = None
) -> LintScanResult:
    with deps.observe_phase("packs"):
        checks = load_pack_checks(config=run.config, deps=deps.packs)
    merged = open_lint_scanner(
        config=run.config,
        checks=checks,
        user_rules=user_rules,
        engine=deps.engine,
        observe_phase=deps.observe_phase,
    )
    with merged as (scanner, selection):
        for check_id in sorted(selection.local_ids & selection.checks.keys()):
            logger.info("lint: the repo's check %s replaces the pack check", check_id)
        logger.info("lint: running scan")
        try:
            return run_scan_step(run=run, scanner=scanner, deps=deps)
        except ToolNotFoundError as error:
            logger.error("lint: scan: %s", error)
            step = StepFailedError(messages=[str(error)])
            return finish_without_scan(run, step=step)
