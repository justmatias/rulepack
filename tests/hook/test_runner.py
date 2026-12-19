import logging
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
def test_post_edit_reports_a_finding_when_an_edited_file_breaks_a_rule(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("try:\n    pass\nexcept:\n    pass\n", encoding="utf-8")
    request = HookInput(
        directory=lint_sandbox, paths=[target], session_id="", continuation=False
    )

    report = post_edit_runner.report(list(post_edit_runner.scan(request)))

    assert any("sample-error" in line for line in report)


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_reports_nothing_when_no_rule_applies_to_the_edited_file(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    notes = lint_sandbox / "notes.md"
    notes.write_text("# notes\n", encoding="utf-8")
    request = HookInput(
        directory=lint_sandbox, paths=[notes], session_id="", continuation=False
    )

    assert not post_edit_runner.report(list(post_edit_runner.scan(request)))


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_keeps_lint_progress_out_of_the_log_when_it_scans(
    *,
    lint_sandbox: Path,
    post_edit_runner: HookRunner,
    caplog: pytest.LogCaptureFixture,
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    request = HookInput(
        directory=lint_sandbox, paths=[target], session_id="", continuation=False
    )
    caplog.set_level(logging.INFO, logger="rulepack")
    assert logging.getLogger("rulepack").level == logging.INFO

    list(post_edit_runner.scan(request))

    assert "lint:" not in caplog.text
    assert logging.getLogger("rulepack").level == logging.INFO
