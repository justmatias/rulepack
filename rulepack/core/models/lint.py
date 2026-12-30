from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.core.models.config import ResolvedConfig
from rulepack.core.shared import Severity, StrictModel, normalize_file_key


class Finding(StrictModel):
    file: str = Field(min_length=1)
    line: int = Field(ge=1, description="One-based start line.")
    rule: str = Field(min_length=1)
    severity: Severity
    message: str
    column: int = Field(
        ge=1, description="One-based start column, in Unicode code points."
    )
    end_line: int = Field(ge=1, description="One-based end line.")
    end_column: int = Field(
        ge=1, description="One-based exclusive end column, in code points."
    )
    note: str | None = Field(default=None)


class EngineError(StrictModel):
    messages: list[str]


type ScanOutcome = list[Finding] | EngineError


class JsonScanFindings(StrictModel):
    findings: list[Finding]
    files: set[Path] | None = Field(
        default=None,
    )


type JsonScanResult = JsonScanFindings | EngineError


class TextScanResult(StrictModel):
    ok: bool
    stdout: str
    stderr: str
    files: set[Path] | None = Field(
        default=None,
    )


type InspectionOutcome = dict[str, str] | EngineError


class FullRootTarget(StrictModel):
    excludes: tuple[str, ...]


class FileListTarget(StrictModel):
    files: list[str] = Field(min_length=1)


type ScanTarget = FullRootTarget | FileListTarget


class StepPassed(StrictModel):
    pass


class StepSkipped(StrictModel):
    reason: str


class StepFailedFindings(StrictModel):
    findings: list[Finding] = Field(min_length=1)

    def list_finding_files(self, *, root: Path) -> set[str]:
        return {
            normalize_file_key(finding.file, root=root) for finding in self.findings
        }


class StepFailedError(StrictModel):
    messages: list[str] = Field(min_length=1)


class StepFailedReport(StrictModel):
    pass


type TextStepResult = StepPassed | StepSkipped | StepFailedError | StepFailedReport
type FindingsStepResult = (
    StepPassed | StepSkipped | StepFailedFindings | StepFailedError
)
type StepResult = TextStepResult | FindingsStepResult


def judge_findings(findings: list[Finding]) -> StepPassed | StepFailedFindings:
    return StepFailedFindings(findings=findings) if findings else StepPassed()


def list_findings(step: FindingsStepResult) -> list[Finding]:
    match step:
        case StepFailedFindings(findings=findings):
            return findings
        case StepPassed() | StepSkipped() | StepFailedError():
            return []
        case _ as unreachable:
            assert_never(unreachable)


class FullScan(StrictModel):
    pass


class EmptySelection(StrictModel):
    pass


class ExplicitFiles(StrictModel):
    files: list[Path] = Field(min_length=1)


class ChangedSelection(StrictModel):
    files: list[Path] = Field(min_length=1)
    diff_base: str | None


type ScanSelection = FullScan | EmptySelection | ExplicitFiles | ChangedSelection


def list_selected_files(selection: ScanSelection) -> list[Path]:
    match selection:
        case ExplicitFiles(files=files) | ChangedSelection(files=files):
            return files
        case FullScan() | EmptySelection():
            return []
        case _ as unreachable:
            assert_never(unreachable)


def find_diff_base(selection: ScanSelection) -> str | None:
    match selection:
        case ChangedSelection(diff_base=diff_base):
            return diff_base
        case FullScan() | EmptySelection() | ExplicitFiles():
            return None
        case _ as unreachable:
            assert_never(unreachable)


class BaseLintRun(StrictModel):
    config: ResolvedConfig
    selection: ScanSelection = Field(
        default_factory=FullScan,
    )


class TextLintRun(BaseLintRun):
    pass


class FindingsLintRun(BaseLintRun):
    changed_lines_base: str | None = Field(
        default=None,
    )


type LintRun = TextLintRun | FindingsLintRun


class BaseLintResult(StrictModel):
    selection: ScanSelection


class TextLintResult(BaseLintResult):
    step: TextStepResult
    report: TextScanResult | None = Field(default=None)


class FindingsLintResult(BaseLintResult):
    step: FindingsStepResult


type LintScanResult = TextLintResult | FindingsLintResult


class ChangedLines(StrictModel):
    untracked: set[str] = Field(
        default_factory=set,
    )
    ranges: dict[str, list[tuple[int, int]]] = Field(
        default_factory=dict,
    )

    def touches(self, finding: Finding, *, root: Path) -> bool:
        path = normalize_file_key(finding.file, root=root)
        if path in self.untracked:
            return True
        return any(
            range_start <= finding.end_line and finding.line <= range_end
            for range_start, range_end in self.ranges.get(path, [])
        )

    def keep_touched(self, findings: list[Finding], *, root: Path) -> list[Finding]:
        return [finding for finding in findings if self.touches(finding, root=root)]
