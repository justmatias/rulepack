import json

import pytest
from pydantic import ValidationError

from rulepack.engine import Finding
from rulepack.lint import StepResult


def test_step_result_has_no_diagnostics_when_findings_are_missing_or_empty(
    result_without_findings: str,
) -> None:
    result = StepResult.model_validate_json(result_without_findings)

    assert (result.messages, result.findings) == ([], [])


def test_step_result_splits_messages_from_matches_when_findings_are_mixed(
    finding_with_range_and_note: Finding,
) -> None:
    raw = json.dumps({
        "ok": False,
        "findings": ["error: bad rule", finding_with_range_and_note.model_dump()],
    })

    result = StepResult.model_validate_json(raw)

    assert (result.messages, result.findings) == (
        ["error: bad rule"],
        [finding_with_range_and_note],
    )


def test_step_result_lists_messages_first_when_serialized(
    finding_with_range_and_note: Finding,
) -> None:
    original = StepResult(
        ok=False, messages=["error: bad rule"], findings=[finding_with_range_and_note]
    )

    wire = original.model_dump_json()

    assert json.loads(wire)["findings"] == [
        "error: bad rule",
        finding_with_range_and_note.model_dump(),
    ]
    assert StepResult.model_validate_json(wire) == original


def test_step_result_raises_validation_error_when_findings_are_not_an_array(
    result_with_non_array_findings: str,
) -> None:
    with pytest.raises(ValidationError):
        StepResult.model_validate_json(result_with_non_array_findings)
