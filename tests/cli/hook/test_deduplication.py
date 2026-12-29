from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


@pytest.mark.usefixtures("_write_violating_target", "_write_damaged_session_lock")
def test_hook_warns_when_session_lock_is_damaged(
    lint_sandbox: Path, run_hook: RunCommand
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="damaged")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "report unavailable: file is not a database" in result.stderr
