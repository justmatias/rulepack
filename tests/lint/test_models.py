import json

from rulepack.engine import Finding
from rulepack.lint import StepResult


def test_step_result_lists_messages_first_when_serialized(
    finding_with_range_and_note: Finding,
) -> None:
    result = StepResult(
        ok=False, messages=["error: bad rule"], findings=[finding_with_range_and_note]
    )

    wire = result.model_dump_json()

    assert json.loads(wire)["findings"] == [
        "error: bad rule",
        finding_with_range_and_note.model_dump(),
    ]


def test_step_result_has_no_engine_error_when_a_text_scan_only_fails() -> None:
    result = StepResult(ok=False)

    assert not result.has_engine_error()
