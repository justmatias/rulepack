import pytest

from rulepack.core.hook.policy import filter_scan_result
from rulepack.core.models.lint import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
)
from rulepack.core.shared import Severity
from tests.conftest import FindingFactory


@pytest.mark.parametrize(
    ("threshold", "visible"), [("error", 1), ("warning", 2), ("info", 3), ("hint", 4)]
)
def test_filter_keeps_findings_at_or_above_the_threshold_when_severities_are_mixed(
    *,
    threshold: Severity,
    visible: int,
    finding_factory: type[FindingFactory],
) -> None:
    findings = [
        finding_factory.build(severity=value)
        for value in ("error", "warning", "info", "hint")
    ]
    scan = StepFailedFindings(findings=findings)

    result = filter_scan_result(scan, min_severity=threshold)

    assert result == StepFailedFindings(findings=findings[:visible])


@pytest.mark.parametrize(
    "scan",
    [
        pytest.param(StepPassed(), id="passed"),
        pytest.param(StepSkipped(reason="no files to scan"), id="skipped"),
        pytest.param(StepFailedError(messages=["error: broken rule"]), id="error"),
        pytest.param(StepFailedReport(), id="report"),
    ],
)
def test_filter_keeps_the_scan_when_it_has_no_findings(scan: StepResult) -> None:
    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_passes_the_scan_when_no_finding_meets_the_threshold(
    finding_factory: type[FindingFactory],
) -> None:
    scan = StepFailedFindings(
        findings=[finding_factory.build(severity=s) for s in ("warning", "hint")]
    )

    assert filter_scan_result(scan, min_severity="error") == StepPassed()
