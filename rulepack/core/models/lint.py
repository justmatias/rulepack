from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.core.models.config import ResolvedConfig
from rulepack.core.shared import Severity, StrictModel, normalize_file_key


class Finding(StrictModel):
    file: str = Field(min_length=1)
    line: int = Field(ge=1, description="One-based start line.")
    rule: str = Field(min_length=1, description="The ast-grep rule ID.")
    severity: Severity
    message: str
    column: int = Field(
        ge=1, description="One-based start column, in Unicode code points."
    )
    end_line: int = Field(ge=1, description="One-based end line.")
    end_column: int = Field(
        ge=1, description="One-based exclusive end column, in code points."
    )
    note: str | None = Field(
        default=None, description="The rule author's note, flattened and capped."
    )


class EngineError(StrictModel):
    """ast-grep could not finish the scan, so its findings are not the full set."""

    messages: list[str] = Field(description="What ast-grep or rulepack reported.")


type ScanOutcome = list[Finding] | EngineError


class JsonScanFindings(StrictModel):
    """The result of a JSON-mode ast-grep scan that finished."""

    findings: list[Finding] = Field(description="Check matches in the scanned code.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


type JsonScanResult = JsonScanFindings | EngineError


class TextScanResult(StrictModel):
    """The result of a text-mode ast-grep scan."""

    ok: bool = Field(description="Whether the scan exited cleanly with no stdout.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


type InspectionOutcome = dict[str, str] | EngineError


class FullRootTarget(StrictModel):
    """Scan the whole root."""

    excludes: tuple[str, ...] = Field(description="Glob patterns left out of the scan.")


class FileListTarget(StrictModel):
    """Scan the listed files."""

    files: list[str] = Field(min_length=1, description="Paths to scan from the root.")


type ScanTarget = FullRootTarget | FileListTarget


class StepPassed(StrictModel):
    """The step ran and found no problem."""


class StepSkipped(StrictModel):
    """The step did not run, which is not a failure."""

    reason: str = Field(description="Why the step did not run.")


class StepFailedFindings(StrictModel):
    """Checks matched the scanned code."""

    findings: list[Finding] = Field(
        min_length=1, description="Check matches in the scanned code."
    )

    def list_finding_files(self, *, root: Path) -> set[str]:
        """The files with findings, as normalized paths relative to `root`."""
        return {
            normalize_file_key(finding.file, root=root) for finding in self.findings
        }


class StepFailedError(StrictModel):
    """The step went wrong or could not finish."""

    messages: list[str] = Field(
        min_length=1, description="Diagnostics from a step that went wrong."
    )


class StepFailedReport(StrictModel):
    """A text-mode scan failed, and ast-grep's own report explains why."""


type StepResult = (
    StepPassed | StepSkipped | StepFailedFindings | StepFailedError | StepFailedReport
)


def judge_findings(findings: list[Finding]) -> StepPassed | StepFailedFindings:
    """Fail on any finding."""
    return StepFailedFindings(findings=findings) if findings else StepPassed()


def list_findings(step: StepResult) -> list[Finding]:
    """The step's findings; only a step that failed on findings has any."""
    match step:
        case StepFailedFindings(findings=findings):
            return findings
        case StepPassed() | StepSkipped() | StepFailedError() | StepFailedReport():
            return []
        case _ as unreachable:
            assert_never(unreachable)


class FullScan(StrictModel):
    """Every file under the config root."""


class EmptySelection(StrictModel):
    """No file to scan."""


class ExplicitFiles(StrictModel):
    """Files the caller named."""

    files: list[Path] = Field(min_length=1, description="Selected paths.")


class ChangedSelection(StrictModel):
    """The changed files."""

    files: list[Path] = Field(min_length=1, description="Changed paths.")
    diff_base: str | None = Field(
        description=(
            "The commit the files were compared with; None before the first commit."
        )
    )


type ScanSelection = FullScan | EmptySelection | ExplicitFiles | ChangedSelection


def list_selected_files(selection: ScanSelection) -> list[Path]:
    """The files the selection names; a full scan names none."""
    match selection:
        case ExplicitFiles(files=files) | ChangedSelection(files=files):
            return files
        case FullScan() | EmptySelection():
            return []
        case _ as unreachable:
            assert_never(unreachable)


def find_diff_base(selection: ScanSelection) -> str | None:
    """The commit the selected files were compared with, when there is one."""
    match selection:
        case ChangedSelection(diff_base=diff_base):
            return diff_base
        case FullScan() | EmptySelection() | ExplicitFiles():
            return None
        case _ as unreachable:
            assert_never(unreachable)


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


class ChangedLines(StrictModel):
    """Changed line ranges of a project relative to a base commit."""

    untracked: set[str] = Field(
        default_factory=set,
        description="Normalized relative paths of untracked files (all lines changed).",
    )
    ranges: dict[str, list[tuple[int, int]]] = Field(
        default_factory=dict,
        description="Normalized relative path to inclusive (start, end) changed line ranges.",
    )

    def touches(self, finding: Finding, *, root: Path) -> bool:
        """True when the finding overlaps a changed line or is in an untracked file."""
        path = normalize_file_key(finding.file, root=root)
        if path in self.untracked:
            return True
        return any(
            range_start <= finding.end_line and finding.line <= range_end
            for range_start, range_end in self.ranges.get(path, [])
        )

    def keep_touched(self, findings: list[Finding], *, root: Path) -> list[Finding]:
        """Return the findings that a change touches."""
        return [finding for finding in findings if self.touches(finding, root=root)]
