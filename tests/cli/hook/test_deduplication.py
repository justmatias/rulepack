import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest

from rulepack.hook.state import SessionState, locate_session_state_path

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
    first = run_session_post_edit(session_id="seq")
    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr

    two_finding_target.write_text(
        bare_except_source + "print(1)\neval('1')\n", encoding="utf-8"
    )
    second = run_session_post_edit(session_id="seq")
    assert second.returncode == 2
    assert "sample-eval" in second.stderr
    assert "sample-error" not in second.stderr
    assert "sample-warning" not in second.stderr

    two_finding_target.write_text(bare_except_source + "eval('1')\n", encoding="utf-8")
    third = run_session_post_edit(session_id="seq")
    assert (third.returncode, third.stdout, third.stderr) == QUIET

    two_finding_target.write_text(
        bare_except_source + "print(1)\neval('1')\n", encoding="utf-8"
    )
    fourth = run_session_post_edit(session_id="seq")
    assert fourth.returncode == 2
    assert "sample-warning" in fourth.stderr
    assert "sample-error" not in fourth.stderr
    assert "sample-eval" not in fourth.stderr

    stop = run_hook(repository=lint_sandbox, event="stop", session_id="seq")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


@pytest.mark.usefixtures("_write_two_warning_target")
def test_post_edit_suppresses_repeats_when_lines_shift_or_occurrences_repeat(
    *,
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    two_warning_target: Path,
) -> None:
    first = run_session_post_edit(session_id="lines")
    assert first.returncode == 2
    assert "target.py:1 " in first.stderr
    assert "target.py:2 " in first.stderr

    two_warning_target.write_text("\n\n\nprint(1)\nprint(2)\n", encoding="utf-8")
    shifted = run_session_post_edit(session_id="lines")
    assert (shifted.returncode, shifted.stdout, shifted.stderr) == QUIET

    two_warning_target.write_text("\n\n\nprint(2)\n", encoding="utf-8")
    reduced = run_session_post_edit(session_id="lines")
    assert (reduced.returncode, reduced.stdout, reduced.stderr) == QUIET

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
    run_hook_with_short_budget: Callable[..., subprocess.CompletedProcess[str]],
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    first = run_session_post_edit(session_id="timeout", file_path="a.py")
    assert first.returncode == 2

    timed_out = run_hook_with_short_budget(
        repository=lint_sandbox,
        min_severity="warning",
        session_id="timeout",
        tool_input={"file_path": "a.py"},
    )
    assert timed_out.returncode == 0
    assert "timed out" in timed_out.stderr

    stop = run_hook(repository=lint_sandbox, event="stop", session_id="timeout")
    assert "a.py" not in stop.stderr
    assert "b.py" in stop.stderr


@pytest.mark.usefixtures("_copy_violations_to_nested_project")
def test_post_edit_delivers_omitted_findings_later_when_two_projects_overflow(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_project_violating_patch: str,
) -> None:
    run = partial(
        run_hook,
        repository=lint_sandbox,
        event="post-edit",
        session_id="overflow",
        tool_name="apply_patch",
        tool_input={"command": two_project_violating_patch},
    )

    *first, first_footer = run().stderr.splitlines()
    *second, second_footer = run().stderr.splitlines()

    assert not set(first) & set(second)
    omitted_first = int(first_footer.split()[1])
    assert len(second) + int(second_footer.split()[1]) == omitted_first


@pytest.mark.usefixtures("_write_violating_target")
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


@pytest.mark.usefixtures("_write_two_warning_files")
def test_stop_stays_quiet_when_concurrent_edits_report_both_files(
    *,
    lint_sandbox: Path,
    run_hook_process: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """Uses processes to test the session lock between two running hooks."""
    post_edit = partial(
        run_hook_process,
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="shared",
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        edits = [
            pool.submit(post_edit, tool_input={"file_path": path})
            for path in ("a.py", "b.py")
        ]
        assert [edit.result().returncode for edit in edits] == [2, 2]
    stop = run_hook_process(repository=lint_sandbox, event="stop", session_id="shared")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


@pytest.mark.usefixtures("_write_two_warning_target")
def test_stop_preserves_history_when_post_edit_filters_warnings(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    first = run_hook(repository=lint_sandbox, event="stop", session_id="warnings")
    assert "sample-warning" in first.stderr
    edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        session_id="warnings",
        tool_input={"file_path": "target.py"},
    )
    assert (edit.returncode, edit.stdout, edit.stderr) == QUIET
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="warnings")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target", "_block_session_lock")
def test_hook_warns_when_session_lock_cannot_open(
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="locked")
    assert result.returncode == 0
    assert "report unavailable" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_write_damaged_session_lock")
def test_hook_warns_when_session_lock_is_damaged(
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="damaged")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "report unavailable: file is not a database" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_block_shared_temp_lock")
def test_hook_reports_findings_when_shared_temp_lock_is_blocked(
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="shared")
    assert result.returncode == 2
    assert "sample-error" in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_recovers_findings_when_session_state_holds_invalid_utf8(
    *,
    lint_sandbox: Path,
    run_session_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """An unreadable state file is replaced, not repeated forever."""
    state_path = locate_session_state_path(root=lint_sandbox, session="corrupt")
    state_path.parent.mkdir(parents=True)
    state_path.write_bytes(b"\xff")

    recovered = run_session_post_edit(session_id="corrupt")
    assert recovered.returncode == 2
    assert "sample-error" in recovered.stderr

    assert SessionState.load(state_path).files

    repeated = run_session_post_edit(session_id="corrupt")
    assert (repeated.returncode, repeated.stdout, repeated.stderr) == QUIET
