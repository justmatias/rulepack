from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.core.errors import OperationalError
from rulepack.core.shared import StrictModel, normalize_file_key
from rulepack.engine import Finding


class LintError(OperationalError):
    pass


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
