import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.mark.usefixtures(
    "violating_target", "_configure_project", "_write_personal_rule"
)
def test_hook_reports_personal_rule_when_user_rules_exist(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_event: str,
) -> None:
    result = run_hook(
        repository=lint_sandbox, event=hook_event, tool_input={"file_path": "target.py"}
    )

    assert result.returncode == 2
    assert "target.py:3:1-4:10: personal-error: Personal rule finding" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_conflicting_personal_rule")
def test_hook_uses_project_rule_when_personal_rule_shares_id(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit()

    assert result.returncode == 2
    assert "target.py:3:1-4:10: sample-error: Sample error check" in result.stderr
    assert "Personal rule finding" not in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_lint_ignores_personal_rules_when_user_rules_exist(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack(
        "lint",
        "--json",
        "--files",
        "target.py",
        working_directory=lint_sandbox,
    )

    assert result.returncode == 1
    assert "sample-error" in result.stdout
    assert "personal-error" not in result.stdout


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_post_edit_ignores_an_empty_document_when_it_is_in_a_personal_rule_file(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    user_home: Path,
) -> None:
    rule = user_home / ".config/rulepack/lint/rules/personal-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "\n---\n", encoding="utf-8")

    result = run_post_edit()

    assert result.returncode == 2
    assert "personal-error" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_post_edit_warns_when_a_personal_rule_has_no_id(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    user_home: Path,
) -> None:
    rule = user_home / ".config/rulepack/lint/rules/personal-error.yml"
    rule.write_text("message: No id\n", encoding="utf-8")

    result = run_post_edit()

    assert (result.returncode, result.stdout) == (0, "")
    assert (
        "personal-error.yml: every rule document needs a non-empty string id"
        in result.stderr
    )
