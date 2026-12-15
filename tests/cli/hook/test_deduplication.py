import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import QUIET

EXTRA_RULE = """\
id: sample-eval
language: Python
severity: warning
message: Avoid eval
rule:
  pattern: eval($$$)
"""


def test_post_edit_and_stop_deduplicate_when_findings_change_across_edits(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    (lint_sandbox / "lint" / "rules" / "sample-eval.yml").write_text(
        EXTRA_RULE, encoding="utf-8"
    )
    target = lint_sandbox / "target.py"

    # A + B
    target.write_text(bare_except_source + "print(1)\n", encoding="utf-8")
    first = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="seq",
        tool_input={"file_path": "target.py"},
    )
    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr

    # A + B + C
    target.write_text(bare_except_source + "print(1)\neval('1')\n", encoding="utf-8")
    second = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="seq",
        tool_input={"file_path": "target.py"},
    )
    assert second.returncode == 2
    assert "sample-eval" in second.stderr
    assert "sample-error" not in second.stderr
    assert "sample-warning" not in second.stderr

    # A + C (B removed) -> silence
    target.write_text(bare_except_source + "eval('1')\n", encoding="utf-8")
    third = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="seq",
        tool_input={"file_path": "target.py"},
    )
    assert (third.returncode, third.stdout, third.stderr) == QUIET

    # A + B + C (B reintroduced) -> emit B only
    target.write_text(bare_except_source + "print(1)\neval('1')\n", encoding="utf-8")
    fourth = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="seq",
        tool_input={"file_path": "target.py"},
    )
    assert fourth.returncode == 2
    assert "sample-warning" in fourth.stderr
    assert "sample-error" not in fourth.stderr
    assert "sample-eval" not in fourth.stderr

    # Stop with A + B + C -> silence
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="seq")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


def test_post_edit_suppresses_repeats_when_lines_shift_or_occurrences_repeat(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("print(1)\nprint(2)\n", encoding="utf-8")
    first = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="lines",
        tool_input={"file_path": "target.py"},
    )
    assert first.returncode == 2
    assert len(first.stderr.splitlines()) == 2

    # Shift lines down without changing findings -> silence
    target.write_text("\n\n\nprint(1)\nprint(2)\n", encoding="utf-8")
    shifted = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="lines",
        tool_input={"file_path": "target.py"},
    )
    assert (shifted.returncode, shifted.stdout, shifted.stderr) == QUIET

    # Remove one occurrence -> silence
    target.write_text("\n\n\nprint(2)\n", encoding="utf-8")
    reduced = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="lines",
        tool_input={"file_path": "target.py"},
    )
    assert (reduced.returncode, reduced.stdout, reduced.stderr) == QUIET

    # Reintroduce second occurrence -> emits only the new one
    target.write_text("\n\n\nprint(2)\nprint(3)\n", encoding="utf-8")
    reintroduced = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="lines",
        tool_input={"file_path": "target.py"},
    )
    assert reintroduced.returncode == 2
    assert len(reintroduced.stderr.splitlines()) == 1


def test_post_edit_preserves_state_when_scan_is_partial_or_times_out(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    (lint_sandbox / "a.py").write_text("print(1)\n", encoding="utf-8")
    (lint_sandbox / "b.py").write_text("print(2)\n", encoding="utf-8")

    first = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="partial",
        tool_input={"file_path": "a.py"},
    )
    assert first.returncode == 2
    assert "a.py" in first.stderr

    # Editing b.py must not clear a.py's reported state
    second = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="partial",
        tool_input={"file_path": "b.py"},
    )
    assert second.returncode == 2
    assert "b.py" in second.stderr

    # Timeout must not clear state
    original_config = (lint_sandbox / ".rulepack.toml").read_text(encoding="utf-8")
    append_sandbox_config("[hooks]\ntimeout = 0.000001\n")
    timed_out = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        session_id="partial",
        tool_input={"file_path": "a.py"},
    )
    assert timed_out.returncode == 0
    assert "timed out" in timed_out.stderr

    (lint_sandbox / ".rulepack.toml").write_text(original_config, encoding="utf-8")
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="partial")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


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
