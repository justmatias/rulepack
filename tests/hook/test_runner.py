import math
import subprocess
from pathlib import Path

import pytest

from rulepack.hook import HookInput, HookRunner


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    lint_sandbox: Path,
) -> None:
    runner = HookRunner(event="stop", started=-math.inf)
    request = HookInput(
        directory=lint_sandbox, paths=[], session_id="", continuation=False
    )

    with pytest.raises(subprocess.TimeoutExpired, match="'rulepack lint' timed out"):
        list(runner.scan(request))


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_skips_the_worker_when_no_edited_file_matches_rule_languages(
    *, lint_sandbox: Path, post_edit_runner: HookRunner, lint_calls: list[list[str]]
) -> None:
    notes = lint_sandbox / "notes.md"
    notes.write_text("# notes\n", encoding="utf-8")
    request = HookInput(
        directory=lint_sandbox, paths=[notes], session_id="", continuation=False
    )

    assert not list(post_edit_runner.scan(request))
    assert not lint_calls


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_starts_the_worker_when_an_edited_file_matches_rule_languages(
    *, lint_sandbox: Path, post_edit_runner: HookRunner, lint_calls: list[list[str]]
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    request = HookInput(
        directory=lint_sandbox, paths=[target], session_id="", continuation=False
    )

    assert not lint_calls
    assert len(list(post_edit_runner.scan(request))) == 1
    assert lint_calls == [["--files", str(target)]]
