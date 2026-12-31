from pathlib import Path
from typing import assert_never

from rulepack.core.models.hook import HookEvent
from rulepack.core.models.lint import (
    Finding,
    FindingsStepResult,
    StepFailedError,
    StepFailedFindings,
    StepPassed,
    StepSkipped,
    judge_findings,
)
from rulepack.core.shared import SEVERITY_ORDER, Severity

DEFAULT_MIN_SEVERITY: dict[HookEvent, Severity] = {
    "post-edit": "error",
    "stop": "warning",
}
SEVERITY_RANK: dict[Severity, int] = {
    severity: rank for rank, severity in enumerate(SEVERITY_ORDER)
}


def list_scanning_events(
    *, config_file: Path | None, git_root: Path | None, user_rules: Path | None
) -> frozenset[HookEvent]:
    if config_file is None and user_rules is None:
        return frozenset()
    # Stop scans what differs from HEAD, so it needs a repository.
    if git_root is None:
        return frozenset({"post-edit"})
    return frozenset({"post-edit", "stop"})


def rank_finding_severity(finding: Finding) -> int:
    return SEVERITY_RANK[finding.severity]


def meets_severity(finding: Finding, *, min_severity: Severity) -> bool:
    return rank_finding_severity(finding) <= SEVERITY_RANK[min_severity]


def filter_scan_result(
    scan: FindingsStepResult, *, min_severity: Severity
) -> FindingsStepResult:
    match scan:
        case StepFailedFindings(findings=findings):
            return judge_findings([
                finding
                for finding in findings
                if meets_severity(finding, min_severity=min_severity)
            ])
        case StepPassed() | StepSkipped() | StepFailedError():
            return scan
        case _ as unreachable:
            assert_never(unreachable)
