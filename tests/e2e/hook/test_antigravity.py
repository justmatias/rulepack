import subprocess

import pytest

from .helpers import QUIET, AntigravityResponse, HookProject


def test_reports_only_to_new_conversation_when_edit_already_reported(
    antigravity_edit: subprocess.CompletedProcess[str],
    hook_project: HookProject,
) -> None:
    assert "sample-error" in antigravity_edit.stdout
    stop = hook_project.hook(event="stop", hookEventName="Stop", conversationId="first")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
    fresh = hook_project.hook(
        event="stop", hookEventName="Stop", conversationId="second"
    )
    assert fresh.returncode == 0
    response = AntigravityResponse.model_validate_json(fresh.stdout)
    assert response.model_fields_set == {"decision", "reason"}
    assert response.decision == "continue"
    assert response.reason and "sample-error" in response.reason


@pytest.mark.usefixtures("_write_violating_target", "_write_broken_rule")
def test_allows_stop_when_rule_is_broken(hook_project: HookProject) -> None:
    stop = hook_project.hook(event="stop", hookEventName="Stop")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
