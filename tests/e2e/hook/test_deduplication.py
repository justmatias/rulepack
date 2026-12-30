from concurrent.futures import ThreadPoolExecutor
from functools import partial

import pytest

from rulepack.adapters.sessions import SqliteSessionStateStore

from .helpers import QUIET, HookProject


@pytest.mark.usefixtures("_write_violating_target")
def test_hook_warns_when_session_lock_is_damaged(hook_project: HookProject) -> None:
    directory = SqliteSessionStateStore.locate_state_directory()
    directory.mkdir(parents=True)
    (directory / SqliteSessionStateStore.LOCK_NAME).write_text(
        "not a database " * 100, encoding="utf-8"
    )

    result = hook_project.hook(event="stop", session_id="damaged")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "report unavailable: file is not a database" in result.stderr


def test_stop_stays_quiet_when_concurrent_edits_report_both_files(
    hook_project: HookProject,
) -> None:
    """Uses processes to test the session lock between two running hooks."""
    hook_project.write_text("a.py", "print(1)\n")
    hook_project.write_text("b.py", "print(2)\n")
    post_edit = partial(
        hook_project.hook_process,
        "post-edit",
        min_severity="warning",
        session_id="shared",
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        edits = [
            pool.submit(post_edit, tool_input={"file_path": path})
            for path in ("a.py", "b.py")
        ]
        assert [edit.result().returncode for edit in edits] == [2, 2]
    stop = hook_project.hook_process("stop", session_id="shared")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
