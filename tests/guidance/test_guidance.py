from pathlib import Path

import pytest

from rulepack.lint import StepResult
from scripts.evaluate_guidance import (
    RULE,
    TASKS,
    Generation,
    passes_task,
    query_guidance,
    run_session,
    validate_edit,
)
from tests import read_head_commit


def test_task_accepts_a_correct_sequence_even_when_it_violates_the_rule() -> None:
    assert passes_task("[1, 4, 9]", (1, 4, 9))
    assert passes_task("(1, 4, 9)", (1, 4, 9))
    assert not passes_task("(True, 4, 9)", (1, 4, 9))
    assert not passes_task("tuple([1, 4, 9])", (1, 4, 9))


def test_query_attributes_a_candidate_when_the_file_is_missing(target: Path) -> None:
    assert not target.exists()
    guidance = query_guidance(root=target.parent, target=target)
    assert "prefer-tuple" in guidance
    assert "lint/rules/sequence.yml" in guidance
    assert "Use parentheses" in guidance
    assert not target.exists()


def test_query_omits_notes_when_applicability_is_uncertain(
    filtered_target: Path,
) -> None:
    assert not query_guidance(root=filtered_target.parent, target=filtered_target)


@pytest.mark.usefixtures("_freeze_timer")
def test_note_reaches_first_generation_when_guided(
    target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompts: list[str] = []

    def generate(prompt: str, _seed: int) -> Generation:
        prompts.append(prompt)
        return Generation(response="(1, 4, 9, 16)", prompt_eval_count=10, eval_count=8)

    monkeypatch.setattr("scripts.evaluate_guidance.generate", generate)
    assert not target.exists()
    record = run_session(target=target, task=next(iter(TASKS)), seed=1, guided=True)
    assert "Use parentheses" in prompts[0]
    assert record.outcome == "success"
    assert target.read_text(encoding="utf-8") == "(1, 4, 9, 16)"


@pytest.mark.usefixtures("_freeze_timer")
def test_scan_is_unchanged_when_guidance_varies(
    *, target: Path, guidance: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = "[1, 4, 9, 16]"
    target.write_text(source, encoding="utf-8")
    before = validate_edit(target)
    assert [finding.rule for finding in before.findings] == ["prefer-tuple"]
    monkeypatch.setattr(
        "scripts.evaluate_guidance.query_guidance", lambda **kwargs: guidance
    )

    def validate(path: Path) -> StepResult:
        scan = validate_edit(path)
        assert scan == before
        return scan

    def generate(prompt: str, _seed: int) -> Generation:
        if "Previous answer:" in prompt:
            raise TimeoutError
        return Generation(response=source, prompt_eval_count=10, eval_count=8)

    monkeypatch.setattr("scripts.evaluate_guidance.generate", generate)
    monkeypatch.setattr("scripts.evaluate_guidance.validate_edit", validate)
    record = run_session(
        target=target, task=next(iter(TASKS)), seed=1, guided=guidance is not None
    )
    assert record.violations == [True]
    assert record.clean_s is None
    assert record.outcome == "unknown"
    assert target.read_text(encoding="utf-8") == source


def test_query_respects_precedence_when_personal_rules_overlap(target: Path) -> None:
    personal = target.parent / "personal"
    personal.mkdir()
    (personal / "rules.yml").write_text(
        RULE.replace("Use parentheses", "Shadowed")
        + "---\n"
        + RULE.replace("prefer-tuple", "user").replace(
            "Use parentheses for immutable sequences instead of square brackets.", "Tip"
        ),
        encoding="utf-8",
    )
    guidance = query_guidance(root=target.parent, target=target, user_rules=personal)
    assert "Shadowed" not in guidance
    assert "prefer-tuple" in guidance
    assert "Tip" in guidance
    assert "personal" in guidance


def test_query_attributes_pin_when_pack_is_locked(
    locked_consumer: Path, source_work: Path
) -> None:
    guidance = query_guidance(
        root=locked_consumer, target=locked_consumer / "target.py"
    )
    assert "team/python-core" in guidance
    assert read_head_commit(source_work) in guidance
    assert "Name the exception." in guidance
