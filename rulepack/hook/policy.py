from typing import assert_never

from rulepack.config import SEVERITY_ORDER, Severity
from rulepack.engine import Finding
from rulepack.lint import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
    judge_findings,
)

SEVERITY_RANK: dict[Severity, int] = {
    severity: rank for rank, severity in enumerate(SEVERITY_ORDER)
}


def rank_finding_severity(finding: Finding) -> int:
    """The finding's policy rank; the highest severity ranks first."""
    return SEVERITY_RANK[finding.severity]


def meets_severity(finding: Finding, *, min_severity: Severity) -> bool:
    return rank_finding_severity(finding) <= SEVERITY_RANK[min_severity]


def filter_scan_result(scan: StepResult, *, min_severity: Severity) -> StepResult:
    """Only a scan that failed on filtered findings alone becomes successful."""
    match scan:
        case StepFailedFindings(findings=findings):
            return judge_findings([
                finding
                for finding in findings
                if meets_severity(finding, min_severity=min_severity)
            ])
        case StepPassed() | StepSkipped() | StepFailedError() | StepFailedReport():
            return scan
        case _ as unreachable:
            assert_never(unreachable)
