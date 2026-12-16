import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import QUIET


@pytest.mark.usefixtures("_write_sample_eval_rule")
def test_post_edit_and_stop_deduplicate_when_findings_change_across_edits(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
    bare_except_source: str,
) -> None:
    # A + B
    first = run_session_post_edit(session_id="seq")
    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr

    # A + B + C
    two_finding_target.write_text(
        bare_except_source + "print(1)\neval('1')\n", encoding="utf-8"
    )
    second = run_session_post_edit(session_id="seq")
    assert second.returncode == 2
    assert "sample-eval" in second.stderr
    assert "sample-error" not in second.stderr
    assert "sample-warning" not in second.stderr

    # A + C (B removed) -> silence
    two_finding_target.write_text(bare_except_source + "eval('1')\n", encoding="utf-8")
    third = run_session_post_edit(session_id="seq")
    assert (third.returncode, third.stdout, third.stderr) == QUIET

    # A + B + C (B reintroduced) -> emit B only
    two_finding_target.write_text(
        bare_except_source + "print(1)\neval('1')\n", encoding="utf-8"
    )
    fourth = run_session_post_edit(session_id="seq")
    assert fourth.returncode == 2
    assert "sample-warning" in fourth.stderr
    assert "sample-error" not in fourth.stderr
    assert "sample-eval" not in fourth.stderr

    # Stop with A + B + C -> silence
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="seq")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


def test_post_edit_suppresses_repeats_when_lines_shift_or_occurrences_repeat(
    *,
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    two_warning_target: Path,
) -> None:
    first = run_session_post_edit(session_id="lines")
    assert first.returncode == 2
    assert len(first.stderr.splitlines()) == 2

    # Shift lines down without changing findings -> silence
    two_warning_target.write_text("\n\n\nprint(1)\nprint(2)\n", encoding="utf-8")
    shifted = run_session_post_edit(session_id="lines")
    assert (shifted.returncode, shifted.stdout, shifted.stderr) == QUIET

    # Remove one occurrence -> silence
    two_warning_target.write_text("\n\n\nprint(2)\n", encoding="utf-8")
    reduced = run_session_post_edit(session_id="lines")
    assert (reduced.returncode, reduced.stdout, reduced.stderr) == QUIET

    # Reintroduce second occurrence -> emits only the new one
    two_warning_target.write_text("\n\n\nprint(2)\nprint(3)\n", encoding="utf-8")
    reintroduced = run_session_post_edit(session_id="lines")
    assert reintroduced.returncode == 2
    assert len(reintroduced.stderr.splitlines()) == 1


@pytest.mark.usefixtures("_write_two_warning_files")
def test_post_edit_preserves_unscanned_file_state_when_scan_is_partial(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    first = run_session_post_edit(session_id="partial", file_path="a.py")
    assert first.returncode == 2
    assert "a.py" in first.stderr

    # Editing b.py must not clear a.py's reported state
    second = run_session_post_edit(session_id="partial", file_path="b.py")
    assert second.returncode == 2
    assert "b.py" in second.stderr

    stop = run_hook(repository=lint_sandbox, event="stop", session_id="partial")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


@pytest.mark.usefixtures("_write_two_warning_files")
def test_post_edit_preserves_session_state_when_scan_times_out(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    first = run_session_post_edit(session_id="timeout", file_path="a.py")
    assert first.returncode == 2

    original_config = (lint_sandbox / ".rulepack.toml").read_text(encoding="utf-8")
    append_sandbox_config("[hooks]\ntimeout = 0.000001\n")
    timed_out = run_session_post_edit(session_id="timeout", file_path="a.py")
    assert timed_out.returncode == 0
    assert "timed out" in timed_out.stderr

    (lint_sandbox / ".rulepack.toml").write_text(original_config, encoding="utf-8")
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="timeout")
    assert "a.py" not in stop.stderr


@pytest.mark.usefixtures("violating_target")
def test_post_edit_repeats_findings_when_session_id_is_missing(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    second = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert first.returncode == 2
    assert second.returncode == 2
    assert first.stderr == second.stderr


@pytest.mark.usefixtures("violating_target")
def test_gemini_cli_hooks_isolate_deduplication_when_sessions_are_concurrent(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    session_one_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="AfterTool",
        session_id="gemini-1",
        tool_name="write_file",
        tool_input={"file_path": "target.py"},
    )
    session_one_repeat = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="AfterTool",
        session_id="gemini-1",
        tool_name="write_file",
        tool_input={"file_path": "target.py"},
    )
    session_one_stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-1",
        stop_hook_active=False,
    )
    session_two_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="AfterTool",
        session_id="gemini-2",
        tool_name="write_file",
        tool_input={"file_path": "target.py"},
    )
    session_two_stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-2",
        stop_hook_active=False,
    )

    assert session_one_edit.returncode == 2
    assert "sample-error" in session_one_edit.stderr
    assert (
        session_one_repeat.returncode,
        session_one_repeat.stdout,
        session_one_repeat.stderr,
    ) == QUIET
    assert (
        session_one_stop.returncode,
        session_one_stop.stdout,
        session_one_stop.stderr,
    ) == QUIET
    assert session_two_edit.returncode == 2
    assert "sample-error" in session_two_edit.stderr
    assert (
        session_two_stop.returncode,
        session_two_stop.stdout,
        session_two_stop.stderr,
    ) == QUIET
