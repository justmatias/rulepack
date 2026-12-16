import json

import pytest
from pydantic import TypeAdapter, ValidationError

from rulepack.engine import Finding
from rulepack.lint import StepResult


def test_step_result_defaults_to_empty_when_findings_are_missing_or_empty() -> None:
    missing = StepResult.model_validate({"ok": True})
    empty = StepResult.model_validate({"ok": True, "findings": []})

    assert (missing.ok, missing.messages, missing.findings) == (True, [], [])
    assert (empty.ok, empty.messages, empty.findings) == (True, [], [])


def test_step_result_round_trips_messages_first_when_findings_mix_diagnostics_and_matches() -> (
    None
):
    finding = Finding(
        file="src/app.py",
        line=10,
        end_line=12,
        column=4,
        end_column=18,
        rule="sample-error",
        message="Avoid bare except",
        severity="error",
        note="Catch a specific exception type instead.",
    )
    original = StepResult(ok=False, messages=["engine warning"], findings=[finding])

    wire = original.model_dump_json()
    raw = json.loads(wire)
    assert raw["findings"][0] == "engine warning"
    assert isinstance(raw["findings"][1], dict)

    restored = StepResult.model_validate_json(wire)
    assert restored == original


def test_step_result_raises_validation_error_when_findings_is_not_a_list() -> None:
    adapter = TypeAdapter(dict[str, StepResult])
    for bad_findings in ("oops", {"a": 1}, 42, None):
        payload = json.dumps({"scan": {"ok": False, "findings": bad_findings}})
        with pytest.raises(ValidationError):
            adapter.validate_json(payload)
        with pytest.raises(ValidationError):
            StepResult.model_validate({"ok": False, "findings": bad_findings})
