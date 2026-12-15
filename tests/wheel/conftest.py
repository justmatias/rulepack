import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests import SAMPLE_CHECKS


@pytest.fixture
def _clear_python_import_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.delenv("PYTHONHOME", raising=False)


@pytest.fixture(scope="module")
def installed_wheel_executable(tmp_path_factory: pytest.TempPathFactory) -> str:
    repository_root = Path(__file__).resolve().parents[2]
    distribution = tmp_path_factory.mktemp("wheel-dist")
    subprocess.run(
        ["uv", "build", "--out-dir", str(distribution)],
        cwd=repository_root,
        check=True,
    )
    (wheel,) = distribution.glob("*.whl")

    environment = tmp_path_factory.mktemp("consumer-env")
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(environment)],
        cwd=distribution,
        check=True,
    )
    subprocess.run(
        ["uv", "pip", "install", "--python", str(environment), str(wheel)],
        cwd=distribution,
        check=True,
    )
    scripts = environment / ("Scripts" if sys.platform == "win32" else "bin")
    extension = ".exe" if sys.platform == "win32" else ""
    assert (scripts / f"ast-grep{extension}").is_file()
    return str(scripts / f"rulepack{extension}")


@pytest.fixture
def initialized_consumer(
    fresh_repository: Path, installed_wheel_executable: str
) -> Path:
    subprocess.run(
        [
            installed_wheel_executable,
            "init",
            "--yes",
            "--checks-dir=lint",
            "--pre-commit",
            "--ci=github",
        ],
        cwd=fresh_repository,
        check=True,
    )
    shutil.copy(
        SAMPLE_CHECKS / "rules/sample-error.yml",
        fresh_repository / "lint/rules/sample-error.yml",
    )
    return fresh_repository
