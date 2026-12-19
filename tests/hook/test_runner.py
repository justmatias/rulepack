import math
import subprocess
from pathlib import Path

import pytest

from rulepack.hook import HookInput, HookRunner
from rulepack.hook.session import HookScan


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    lint_sandbox: Path,
) -> None:
    runner = HookRunner(event="stop", started=-math.inf)
    request = HookInput(
        directory=lint_sandbox, paths=[], session_id="", continuation=False
    )

    with pytest.raises(subprocess.TimeoutExpired, match="'rulepack lint' timed out"):
        list(runner.scan(request))


def test_post_edit_skips_the_worker_when_no_edited_file_matches_rule_languages(
    lint_sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    notes = lint_sandbox / "notes.md"
    notes.write_text("# notes\n", encoding="utf-8")

    def fail_if_called(**_: object) -> HookScan:
        raise AssertionError("worker should not start")

    monkeypatch.setattr("rulepack.hook.runner.run_lint", fail_if_called)
    monkeypatch.setattr("rulepack.hook.runner.HOOK_TIMEOUT", math.inf)
    runner = HookRunner(event="post-edit", started=0.0)
    request = HookInput(
        directory=lint_sandbox,
        paths=[notes],
        session_id="",
        continuation=False,
    )

    assert notes.is_file()
    assert not list(runner.scan(request))


def test_post_edit_starts_the_worker_when_an_edited_file_matches_rule_languages(
    lint_sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    calls: list[list[str]] = []

    def record_run_lint(
        *, root: Path, arguments: list[str], timeout: float
    ) -> HookScan:
        del root, timeout
        calls.append(arguments)
        return HookScan(ok=True, files=set())

    monkeypatch.setattr("rulepack.hook.runner.run_lint", record_run_lint)
    monkeypatch.setattr("rulepack.hook.runner.HOOK_TIMEOUT", math.inf)
    runner = HookRunner(event="post-edit", started=0.0)
    request = HookInput(
        directory=lint_sandbox,
        paths=[target],
        session_id="",
        continuation=False,
    )

    assert target.is_file()
    assert not calls
    deliveries = list(runner.scan(request))
    assert len(deliveries) == 1
    assert len(calls) == 1
    assert "--files" in calls[0]
    assert str(target) in calls[0]
