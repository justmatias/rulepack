import pytest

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


@pytest.mark.parametrize(
    ("ok", "messages", "severities", "expected_ok"),
    [
        pytest.param(True, [], [], True, id="scan-is-clean"),
        pytest.param(
            False, ["error: broken rule"], [], False, id="engine-errors-are-kept"
        ),
        pytest.param(False, [], ["warning", "hint"], True, id="findings-filtered-out"),
        pytest.param(
            False, ["engine error"], ["hint"], False, id="messages-kept-with-filtering"
        ),
    ],
)
def test_filter_scan_result_returns_the_expected_result_when_the_scan_varies(
    *,
    finding_factory: type[FindingFactory],
    ok: bool,
    messages: list[str],
    severities: list[str],
    expected_ok: bool,
) -> None:
    scan = StepResult(
        ok=ok,
        messages=messages,
        findings=[finding_factory.build(severity=s) for s in severities],
    )

    assert filter_scan_result(scan, min_severity="error") == StepResult(
        ok=expected_ok, messages=messages, findings=[]
    )
