from rulepack.config import SEVERITY_ORDER, Severity
from rulepack.engine import Finding
from rulepack.lint import StepResult

SEVERITY_RANK: dict[str, int] = {
    severity: rank for rank, severity in enumerate(SEVERITY_ORDER)
}


UNKNOWN_SEVERITY_RANK = len(SEVERITY_RANK)


def rank_finding_severity(finding: Finding) -> int:
    """The finding's policy rank, or `UNKNOWN_SEVERITY_RANK` when unrecognized."""
    return SEVERITY_RANK.get((finding.severity or "").lower(), UNKNOWN_SEVERITY_RANK)


def meets_severity(finding: Finding, *, min_severity: Severity) -> bool:
    """Treat missing and unknown severities like the highest severity."""
    rank = SEVERITY_RANK.get((finding.severity or "").lower(), 0)
    return rank <= SEVERITY_RANK[min_severity]


def filter_scan_result(scan: StepResult, *, min_severity: Severity) -> StepResult:
    """Only a scan that failed on filtered findings alone becomes successful."""
    if scan.ok or not scan.findings:
        return scan
    kept = [
        finding
        for finding in scan.findings
        if meets_severity(finding, min_severity=min_severity)
    ]
    return scan.model_copy(
        update={"ok": not scan.messages and not kept, "findings": kept}
    )
