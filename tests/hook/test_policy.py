import pytest

from rulepack.config import Severity
from rulepack.hook.policy import filter_scan_result
from rulepack.lint import StepResult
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
    scan = StepResult(ok=False, findings=findings)

    result = filter_scan_result(scan, min_severity=threshold)

    assert result == StepResult(ok=False, findings=findings[:visible])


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
def test_filter_fails_only_on_messages_when_no_finding_meets_the_threshold(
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
