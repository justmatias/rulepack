import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests import run_git

from .helpers import QUIET


@pytest.mark.usefixtures("violating_target")
def test_stop_reports_finding_when_changed_file_violates_rule(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert result.returncode == 2
    assert "sample-error" in result.stderr


@pytest.mark.usefixtures("violating_target")
def test_stop_is_silent_when_session_already_reported_findings(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    run_hook(repository=lint_sandbox, event="stop", session_id="one")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_stop_is_silent_when_repository_has_no_config(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_stop_scans_tracked_edit_when_default_base_is_missing(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    commit: Callable[..., None],
    bare_except_source: str,
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    commit(lint_sandbox)
    run_git(lint_sandbox, "branch", "-m", "other")
    (lint_sandbox / "HEAD").touch()
    target.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert result.returncode == 2
    assert "sample-error" in result.stderr


def test_stop_reports_a_finding_again_when_it_returns_after_a_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
    bare_except_source: str,
) -> None:
    run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text("value = 1\n", encoding="utf-8")
    fixed = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (fixed.returncode, fixed.stdout, fixed.stderr) == QUIET
    assert result.returncode == 2
    assert "sample-error" in result.stderr


def test_stop_is_silent_when_stop_hook_active_after_partial_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )
    two_finding_target.write_text("print(1)\n", encoding="utf-8")

    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=True,
    )

    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET


def test_stop_reports_new_findings_when_a_fresh_turn_starts(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )
    two_finding_target.write_text("print(1)\nprint(2)\n", encoding="utf-8")
    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=True,
    )

    fresh_turn = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )

    assert first.returncode == 2
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    assert fresh_turn.returncode == 2
    assert "target.py:2:1-2:9: sample-warning" in fresh_turn.stderr
    assert "target.py:1:1-1:9: sample-warning" not in fresh_turn.stderr
    assert "sample-error" not in fresh_turn.stderr


def test_stop_is_silent_when_cursor_loop_count_is_positive_after_partial_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(repository=lint_sandbox, event="stop", loop_count=0)
    two_finding_target.write_text("print(1)\n", encoding="utf-8")

    continued = run_hook(repository=lint_sandbox, event="stop", loop_count=1)

    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_stop_reports_gemini_after_agent_findings_when_not_a_continuation(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    inactive_stop_flag: dict[str, object],
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-session",
        prompt="Fix the lint issues.",
        prompt_response="Done.",
        **inactive_stop_flag,
    )

    assert result.returncode == 2
    assert "sample-error" in result.stderr
