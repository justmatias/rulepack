from rulepack.engine.outcome import EngineError, Finding
from rulepack.lint.verdict import judge_scan


def test_scan_passes_when_it_found_nothing() -> None:
    assert judge_scan([]).ok


def test_scan_fails_when_it_found_a_finding_at_any_severity(
    finding_at_each_severity: Finding,
) -> None:
    result = judge_scan([finding_at_each_severity])

    assert (result.ok, result.findings) == (False, [finding_at_each_severity])


def test_scan_fails_with_the_engine_messages_when_ast_grep_errors() -> None:
    result = judge_scan(EngineError(messages=["error: bad rule"]))

    assert (result.ok, result.findings) == (False, ["error: bad rule"])
