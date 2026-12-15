from rulepack.config import Severity
from rulepack.hook import filter_scan_result, meets_severity
from rulepack.lint import StepResult

from .helpers import make_finding


def test_meets_severity_classifies_finding_when_threshold_is_applied(
    severity_threshold_case: tuple[str | None, Severity, bool],
) -> None:
    severity, min_severity, expected = severity_threshold_case

    assert meets_severity(make_finding(severity), min_severity=min_severity) is expected


def test_filter_scan_result_returns_unchanged_when_scan_is_clean() -> None:
    scan = StepResult(ok=True)

    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_scan_result_preserves_messages_when_engine_errors() -> None:
    scan = StepResult(ok=False, messages=["error: broken rule"])

    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_scan_result_preserves_failure_when_scan_has_no_findings() -> None:
    scan = StepResult(ok=False)

    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_scan_result_passes_when_all_findings_are_filtered_out() -> None:
    scan = StepResult(
        ok=False,
        findings=[make_finding("warning", rule="w"), make_finding("hint", rule="h")],
    )

    result = filter_scan_result(scan, min_severity="error")

    assert result == StepResult(ok=True, findings=[])


def test_filter_scan_result_keeps_messages_when_findings_are_filtered_out() -> None:
    scan = StepResult(
        ok=False,
        messages=["engine error"],
        findings=[make_finding("hint", rule="h")],
    )

    result = filter_scan_result(scan, min_severity="error")

    assert result == StepResult(ok=False, messages=["engine error"], findings=[])


def test_filter_scan_result_keeps_missing_severity_when_filtering_lower_severities() -> (
    None
):
    error = make_finding("error", rule="e")
    warning = make_finding("warning", rule="w")
    missing = make_finding(None, rule="m")
    scan = StepResult(ok=False, findings=[error, warning, missing])

    result = filter_scan_result(scan, min_severity="error")

    assert result == StepResult(ok=False, findings=[error, missing])
