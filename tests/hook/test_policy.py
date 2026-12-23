from rulepack.config import Severity
from rulepack.hook.policy import filter_scan_result
from rulepack.lint import StepResult
from tests.conftest import FindingFactory


def test_filter_keeps_unclassified_and_matching_findings_when_severities_are_mixed(
    severity_threshold_case: tuple[Severity, int],
    finding_factory: type[FindingFactory],
) -> None:
    threshold, visible = severity_threshold_case
    unclassified = [
        finding_factory.build(severity=value) for value in (None, "unknown")
    ]
    ranked = [
        finding_factory.build(severity=value)
        for value in ("error", "Warning", "info", "hint")
    ]
    scan = StepResult(ok=False, findings=unclassified + ranked)

    result = filter_scan_result(scan, min_severity=threshold)

    assert result == StepResult(ok=False, findings=unclassified + ranked[:visible])


def test_filter_scan_result_returns_unchanged_when_scan_is_clean() -> None:
    scan = StepResult(ok=True)

    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_scan_result_preserves_messages_when_engine_errors() -> None:
    scan = StepResult(ok=False, messages=["error: broken rule"])

    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_scan_result_passes_when_all_findings_are_filtered_out(
    finding_factory: type[FindingFactory],
) -> None:
    scan = StepResult(
        ok=False,
        findings=[
            finding_factory.build(severity="warning"),
            finding_factory.build(severity="hint"),
        ],
    )

    result = filter_scan_result(scan, min_severity="error")

    assert result == StepResult(ok=True, findings=[])


def test_filter_scan_result_keeps_messages_when_findings_are_filtered_out(
    finding_factory: type[FindingFactory],
) -> None:
    scan = StepResult(
        ok=False,
        messages=["engine error"],
        findings=[finding_factory.build(severity="hint")],
    )

    result = filter_scan_result(scan, min_severity="error")

    assert result == StepResult(ok=False, messages=["engine error"], findings=[])
