import subprocess
from collections.abc import Callable
from pathlib import Path

from .helpers import QUIET, HarnessPayloads, read_cursor_message


def test_edit_and_stop_share_history_when_session_matches(
    *,
    violating_target: Path,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    harness_payloads: HarnessPayloads,
) -> None:
    edit, stop, retry = harness_payloads
    first = run_hook(
        repository=lint_sandbox, event="post-edit", min_severity="hint", **edit
    )
    if edit["hook_event_name"] == "postToolUse":
        assert "sample-error" in read_cursor_message(first, "additional_context")
    else:
        assert first.returncode == 2
        assert "sample-error" in first.stderr
    repeated = run_hook(repository=lint_sandbox, event="stop", **stop)
    assert (repeated.returncode, repeated.stdout, repeated.stderr) == QUIET
    violating_target.write_text(
        violating_target.read_text(encoding="utf-8") * 2, encoding="utf-8"
    )
    continued = run_hook(repository=lint_sandbox, event="stop", **stop, **retry)
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    fresh = run_hook(repository=lint_sandbox, event="stop", **stop)
    if stop["hook_event_name"] == "stop":
        assert "sample-error" in read_cursor_message(fresh, "followup_message")
    else:
        assert fresh.returncode == 2
        assert "sample-error" in fresh.stderr


def test_stop_reports_finding_when_cursor_edit_is_after_file_edit(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="afterFileEdit",
        file_path=violating_target.name,
        edits=[{"old_string": "old", "new_string": "new"}],
        conversation_id="conv",
        generation_id="gen-1",
        cursor_version="3.34.23",
    )
    assert "sample-error" in read_cursor_message(edit, "additional_context")

    stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="stop",
        conversation_id="conv",
        generation_id="gen-1",
        cursor_version="3.34.23",
        status="completed",
    )
    assert "sample-error" in read_cursor_message(stop, "followup_message")


def test_stop_returns_followup_when_cursor_event_name_is_absent(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="stop",
        conversation_id="conv",
        cursor_version="3.34.23",
        file_path=violating_target.name,
    )
    assert "sample-error" in read_cursor_message(result, "followup_message")
