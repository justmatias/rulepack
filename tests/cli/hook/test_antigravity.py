import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import QUIET, AntigravityResponse


def test_preserves_result_when_edit_has_findings(
    antigravity_edit: subprocess.CompletedProcess[str],
) -> None:
    edit = antigravity_edit
    assert edit.returncode == 0
    response = AntigravityResponse.model_validate_json(edit.stdout)
    assert response.model_fields_set == {"overwriteResult"}
    assert response.overwriteResult and response.overwriteResult.startswith("Saved\n")
    assert "sample-error" in response.overwriteResult


def test_reports_only_to_new_conversation_when_edit_already_reported(
    *,
    antigravity_edit: subprocess.CompletedProcess[str],
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert "sample-error" in antigravity_edit.stdout
    root = lint_sandbox
    stop = run_hook(
        repository=root, event="stop", hookEventName="Stop", conversationId="first"
    )
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
    fresh = run_hook(
        repository=root, event="stop", hookEventName="Stop", conversationId="second"
    )
    assert fresh.returncode == 0
    response = AntigravityResponse.model_validate_json(fresh.stdout)
    assert response.model_fields_set == {"decision", "reason"}
    assert response.decision == "continue"
    assert response.reason and "sample-error" in response.reason


@pytest.mark.usefixtures("_write_violating_target", "_write_broken_rule")
def test_allows_stop_when_rule_is_broken(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    stop = run_hook(repository=lint_sandbox, event="stop", hookEventName="Stop")
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_allows_stop_when_continuation_is_active(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        hookEventName="Stop",
        continuationActive=True,
    )
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
