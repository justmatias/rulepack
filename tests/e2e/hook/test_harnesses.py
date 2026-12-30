import pytest

from .helpers import (
    CURSOR_STOP,
    QUIET,
    HarnessCase,
    HookProject,
    read_cursor_followup,
)


@pytest.mark.usefixtures("_write_violating_target")
def test_edit_and_stop_share_history_when_session_matches(
    hook_project: HookProject, harness_case: HarnessCase
) -> None:
    first = hook_project.hook(
        event="post-edit", min_severity="hint", payload=harness_case.edit
    )
    assert "sample-error" in harness_case.read_edit_report(first)
    repeated = hook_project.hook(event="stop", payload=harness_case.stop)
    assert (repeated.returncode, repeated.stdout, repeated.stderr) == QUIET
    hook_project.write_text("target.py", hook_project.read_text("target.py") * 2)
    continued = hook_project.hook(
        event="stop", payload={**harness_case.stop, **harness_case.retry}
    )
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    fresh = hook_project.hook(event="stop", payload=harness_case.stop)
    assert "sample-error" in harness_case.read_stop_report(fresh)


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_reports_finding_when_cursor_edit_is_after_file_edit(
    hook_project: HookProject,
) -> None:
    edit = hook_project.hook(
        event="post-edit",
        hook_event_name="afterFileEdit",
        file_path="target.py",
        edits=[{"old_string": "old", "new_string": "new"}],
        conversation_id=CURSOR_STOP["conversation_id"],
        cursor_version=CURSOR_STOP["cursor_version"],
    )
    assert (edit.returncode, edit.stdout, edit.stderr) == QUIET

    stop = hook_project.hook(event="stop", payload=CURSOR_STOP)
    assert "sample-error" in read_cursor_followup(stop)


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_returns_followup_when_cursor_event_name_is_absent(
    hook_project: HookProject,
) -> None:
    payload = {
        key: value for key, value in CURSOR_STOP.items() if key != "hook_event_name"
    }
    result = hook_project.hook(event="stop", payload=payload)
    assert "sample-error" in read_cursor_followup(result)
