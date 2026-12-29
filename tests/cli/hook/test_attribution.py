from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


@pytest.mark.usefixtures("_commit_on_earlier_branch", "_write_uncommitted_print")
def test_stop_omits_earlier_branch_commit_when_reporting_uncommitted_edit(
    lint_sandbox: Path, run_hook: RunCommand
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="branch")

    assert result.returncode == 2
    assert "current.py" in result.stderr
    assert "earlier.py" not in result.stderr
