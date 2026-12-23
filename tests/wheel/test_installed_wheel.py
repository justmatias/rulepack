import json
import shutil
import subprocess
from importlib import metadata
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.lint import StepResult
from tests.helpers import run_command

pytestmark = [
    pytest.mark.slow,
    pytest.mark.usefixtures("_clear_python_import_environment"),
]


def test_reports_distribution_version_when_called_from_installed_wheel(
    installed_wheel_executable: str, fresh_repository: Path
) -> None:
    completed = run_command([installed_wheel_executable, "--version"], fresh_repository)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"rulepack {metadata.version('rulepack')}\n"


def test_consumer_project_works_when_cli_is_installed_from_wheel(
    installed_wheel_executable: str, initialized_consumer: Path
) -> None:
    assert (initialized_consumer / ".rulepack.toml").is_file()
    assert not (initialized_consumer / ".pre-commit-config.yaml").is_file()
    assert not (initialized_consumer / ".github/workflows/rulepack.yml").is_file()

    (initialized_consumer / "app.py").write_text("value = 42\n", encoding="utf-8")
    completed = run_command(
        [installed_wheel_executable, "lint", "--json"], initialized_consumer
    )
    assert completed.returncode == 0, completed.stderr
    report = TypeAdapter(dict[str, StepResult]).validate_json(completed.stdout)
    assert report["scan"] == StepResult(ok=True)


def test_config_lists_sample_rule_when_called_from_installed_wheel(
    installed_wheel_executable: str, initialized_consumer: Path
) -> None:
    completed = run_command(
        [installed_wheel_executable, "config", "--rules", "--json"],
        initialized_consumer,
    )
    assert completed.returncode == 0, completed.stderr
    description = json.loads(completed.stdout)
    assert description["rules"] == [
        {
            "id": "sample-error",
            "origin": "lint/rules/sample-error.yml",
            "commit": None,
            "severity": "error",
            "reason": None,
        }
    ]


def test_hook_reports_violation_when_called_from_installed_wheel(
    *,
    installed_wheel_executable: str,
    initialized_consumer: Path,
    sample_repository: Path,
    tmp_path: Path,
) -> None:
    shutil.copy(
        sample_repository / "invalid/sample_error.py",
        initialized_consumer / "target.py",
    )
    completed = subprocess.run(
        [installed_wheel_executable, "hook", "post-edit"],
        cwd=tmp_path,
        input=json.dumps({
            "cwd": str(initialized_consumer),
            "tool_input": {"file_path": "target.py"},
        }),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (completed.returncode, completed.stdout) == (2, "")
    expected_diagnostic = (
        "target.py sample-error: "
        "Sample error check: name the exception instead of a bare `except:`. "
        "Lines 4:5-5:20."
    )
    assert completed.stderr.splitlines() == [expected_diagnostic]
