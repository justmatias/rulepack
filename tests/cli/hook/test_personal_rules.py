from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


@pytest.mark.usefixtures(
    "_write_violating_target", "_configure_project", "_write_personal_rule"
)
def test_hook_reports_personal_rule_when_user_rules_exist(
    *, lint_sandbox: Path, run_hook: RunCommand, hook_event: str
) -> None:
    result = run_hook(
        repository=lint_sandbox, event=hook_event, tool_input={"file_path": "target.py"}
    )

    assert result.returncode == 2
    assert "target.py:3 personal-error: Personal rule finding" in result.stderr
