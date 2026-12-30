import json
import shutil
import subprocess
from importlib import metadata
from pathlib import Path
from pkgutil import iter_modules

import pytest
from pydantic import TypeAdapter

from rulepack.adapters import cli
from rulepack.adapters.cli import StepReport
from tests.helpers.integration import run_command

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


def test_every_registered_command_loads_when_called_from_installed_wheel(
    installed_wheel_executable: str, fresh_repository: Path
) -> None:
    assert cli.__file__ is not None
    modules = list(iter_modules([str(Path(cli.__file__).parent / "commands")]))
    assert modules
    for module in modules:
        completed = run_command(
            [installed_wheel_executable, module.name, "--help"], fresh_repository
        )
        assert completed.returncode == 0, completed.stderr
        assert f"Usage: rulepack {module.name}" in completed.stdout


def test_lint_scans_a_consumer_project_when_called_from_installed_wheel(
    installed_wheel_executable: str, initialized_consumer: Path
) -> None:
    assert (initialized_consumer / ".rulepack.toml").is_file()

    (initialized_consumer / "app.py").write_text("value = 42\n", encoding="utf-8")
    completed = run_command(
        [installed_wheel_executable, "lint", "--json"], initialized_consumer
    )
    assert completed.returncode == 0, completed.stderr
    report = TypeAdapter(dict[str, StepReport]).validate_json(completed.stdout)
    assert report["scan"] == StepReport(ok=True)


def test_config_reads_rules_when_called_from_installed_wheel(
    installed_wheel_executable: str, initialized_consumer: Path
) -> None:
    completed = run_command(
        [installed_wheel_executable, "config", "--rules", "--json"],
        initialized_consumer,
    )
    assert completed.returncode == 0, completed.stderr
    rules = json.loads(completed.stdout)["rules"]
    assert [rule["id"] for rule in rules] == ["sample-error"]


def test_packs_validate_runs_rule_tests_when_called_from_installed_wheel(
    installed_wheel_executable: str, source_work: Path
) -> None:
    completed = run_command(
        [installed_wheel_executable, "packs", "validate", "--json"], source_work
    )
    assert completed.returncode == 0, completed.stderr
    report = TypeAdapter(dict[str, StepReport]).validate_json(completed.stdout)
    assert report["packs"] == StepReport(ok=True)


def test_hook_install_writes_settings_when_called_from_installed_wheel(
    installed_wheel_executable: str, fresh_repository: Path
) -> None:
    settings = fresh_repository / ".claude/settings.json"
    assert not settings.exists()

    completed = run_command(
        [installed_wheel_executable, "hook", "install", "--harness", "claude"],
        fresh_repository,
    )

    assert completed.returncode == 0, completed.stderr
    assert settings.is_file()
    hooks = json.loads(settings.read_text(encoding="utf-8"))["hooks"]
    assert set(hooks) == {"PostToolUse", "Stop"}


def test_hook_post_edit_reports_violation_when_called_from_installed_wheel(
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
    assert "sample-error" in completed.stderr
