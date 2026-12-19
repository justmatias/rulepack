import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import (
    CURSOR_STOP,
    QUIET,
    HarnessCase,
    read_cursor_followup,
)


@pytest.mark.usefixtures("_write_violating_target")
def test_edit_and_stop_share_history_when_session_matches(
    *,
    violating_target: Path,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    harness_case: HarnessCase,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="hint",
        **harness_case.edit,
    )
    assert "sample-error" in harness_case.read_edit_report(first)
    repeated = run_hook(repository=lint_sandbox, event="stop", **harness_case.stop)
    assert (repeated.returncode, repeated.stdout, repeated.stderr) == QUIET
    violating_target.write_text(
        violating_target.read_text(encoding="utf-8") * 2, encoding="utf-8"
    )
    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        **harness_case.stop,
        **harness_case.retry,
    )
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    fresh = run_hook(repository=lint_sandbox, event="stop", **harness_case.stop)
    assert "sample-error" in harness_case.read_stop_report(fresh)


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_reports_finding_when_cursor_edit_is_after_file_edit(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="afterFileEdit",
        file_path="target.py",
        edits=[{"old_string": "old", "new_string": "new"}],
        conversation_id=CURSOR_STOP["conversation_id"],
        cursor_version=CURSOR_STOP["cursor_version"],
    )
    assert (edit.returncode, edit.stdout, edit.stderr) == QUIET

    stop = run_hook(repository=lint_sandbox, event="stop", **CURSOR_STOP)
    assert "sample-error" in read_cursor_followup(stop)


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_returns_followup_when_cursor_event_name_is_absent(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    payload = {
        key: value for key, value in CURSOR_STOP.items() if key != "hook_event_name"
    }
    result = run_hook(repository=lint_sandbox, event="stop", **payload)
    assert "sample-error" in read_cursor_followup(result)
