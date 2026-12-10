import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.lint import StepResult
from tests import SAMPLE_CHECKS, run_command


@pytest.mark.slow
@pytest.mark.usefixtures("_clear_python_import_environment")
def test_consumer_project_works_when_cli_is_installed_from_wheel(
    *, repository_root: Path, fresh_repository: Path, tmp_path: Path
) -> None:
    distribution = tmp_path / "dist"
    subprocess.run(
        ["uv", "build", "--out-dir", str(distribution)], cwd=repository_root, check=True
    )
    (wheel,) = distribution.glob("*.whl")

    environment = tmp_path / "consumer-env"
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(environment)],
        cwd=fresh_repository,
        check=True,
    )
    subprocess.run(
        ["uv", "pip", "install", "--python", str(environment), str(wheel)],
        cwd=fresh_repository,
        check=True,
    )
    scripts = environment / ("Scripts" if sys.platform == "win32" else "bin")
    extension = ".exe" if sys.platform == "win32" else ""
    assert (scripts / f"ast-grep{extension}").is_file()

    executable = str(scripts / f"rulepack{extension}")
    subprocess.run(
        [
            executable,
            "init",
            "--yes",
            "--checks-dir=lint",
            "--pre-commit",
            "--ci=github",
        ],
        cwd=fresh_repository,
        check=True,
    )
    assert (fresh_repository / ".rulepack.toml").is_file()
    assert (fresh_repository / ".pre-commit-config.yaml").is_file()
    assert (fresh_repository / ".github/workflows/rulepack.yml").is_file()

    shutil.copy(
        SAMPLE_CHECKS / "rules/sample-error.yml",
        fresh_repository / "lint/rules/sample-error.yml",
    )
    (fresh_repository / "app.py").write_text("value = 42\n", encoding="utf-8")
    completed = run_command([executable, "lint", "--json"], fresh_repository)
    assert completed.returncode == 0, completed.stderr
    report = TypeAdapter(dict[str, StepResult]).validate_json(completed.stdout)
    assert report["scan"] == StepResult(ok=True)
