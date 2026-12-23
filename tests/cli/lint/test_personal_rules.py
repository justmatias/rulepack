import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.lint import StepResult


@pytest.mark.usefixtures("_write_violating_target", "_write_personal_rule")
def test_lint_ignores_personal_rules_when_user_rules_exist(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack(
        "lint",
        "--json",
        "target.py",
        working_directory=lint_sandbox,
    )

    assert result.returncode == 1
    assert "sample-error" in result.stdout
    assert "personal-error" not in result.stdout


@pytest.mark.usefixtures("_write_violating_target", "_write_personal_rule")
def test_lint_includes_personal_rules_when_flag_is_passed(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack(
        "lint",
        "--personal-rules",
        "--json",
        "target.py",
        working_directory=lint_sandbox,
    )

    assert result.returncode == 1
    report = TypeAdapter(dict[str, StepResult]).validate_json(result.stdout)
    assert {finding.rule for finding in report["scan"].findings} == {
        "sample-error",
        "personal-error",
    }
