from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.lint import StepResult

SEVERITY_RANK: dict[str, int] = {
    "hint": 0,
    "info": 1,
    "warning": 2,
    "error": 3,
}


def meets_severity(finding: Finding, *, min_severity: Severity) -> bool:
    """True when the finding's severity meets `min_severity` or cannot be classified."""
    if finding.severity is None:
        return True
    rank = SEVERITY_RANK.get(finding.severity.lower())
    return rank is None or rank >= SEVERITY_RANK[min_severity]


def filter_scan_result(scan: StepResult, *, min_severity: Severity) -> StepResult:
    """Filter a scan's findings by `min_severity`, preserving engine failures.

    When every finding is filtered out and there are no error messages, the
    filtered result passes (`ok=True`) so the hook stays silent.
    """
    if scan.ok or not scan.findings:
        return scan
    kept = [
        finding
        for finding in scan.findings
        if meets_severity(finding, min_severity=min_severity)
    ]
    return scan.model_copy(
        update={
            "ok": not scan.messages and not kept,
            "findings": kept,
        }
    )
