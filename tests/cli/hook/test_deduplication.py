from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand

from .helpers import QUIET


@pytest.mark.usefixtures("_write_violating_target", "_write_damaged_session_lock")
def test_hook_warns_when_session_lock_is_damaged(
    lint_sandbox: Path, run_hook: RunCommand
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="damaged")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "report unavailable: file is not a database" in result.stderr


@pytest.mark.usefixtures("_write_two_warning_files")
def test_stop_stays_quiet_when_concurrent_edits_report_both_files(
    *, lint_sandbox: Path, run_hook_process: RunCommand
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
