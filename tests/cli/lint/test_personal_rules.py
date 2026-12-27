import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.lint import StepResult


@pytest.mark.usefixtures("_write_violating_target", "_write_personal_rule")
@pytest.mark.parametrize(
    ("extra_arguments", "expected_rules"),
    [
        pytest.param([], {"sample-error"}, id="personal-rules-ignored"),
        pytest.param(
            ["--personal-rules"],
            {"sample-error", "personal-error"},
            id="personal-rules-included",
        ),
    ],
)
def test_lint_scans_personal_rules_only_when_the_flag_is_passed(
    *,
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    extra_arguments: list[str],
    expected_rules: set[str],
) -> None:
    result = run_rulepack(
        "lint",
        *extra_arguments,
        "--json",
        "target.py",
        working_directory=lint_sandbox,
    )

    assert result.returncode == 1
    report = TypeAdapter(dict[str, StepResult]).validate_json(result.stdout)
    assert {finding.rule for finding in report["scan"].findings} == expected_rules
