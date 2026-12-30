import pytest

from .helpers import HookProject


@pytest.mark.usefixtures(
    "_write_violating_target", "_configure_project", "_write_personal_rule"
)
def test_hook_reports_personal_rule_when_user_rules_exist(
    hook_project: HookProject, hook_event: str
) -> None:
    result = hook_project.hook(event=hook_event, tool_input={"file_path": "target.py"})

    assert result.returncode == 2
    assert "target.py:3 personal-error: Personal rule finding" in result.stderr
