import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import BaseModel, Field

from tests.helpers import (
    SAMPLE_CHECKS,
    SAMPLE_ERROR,
    init_git_repository,
    read_head_commit,
)

COMPATIBILITY_FIXTURES = Path(__file__).resolve().parent / "fixtures"
FROZEN_SOURCE_URL = "https://example.invalid/frozen-source.git"
FROZEN_COMMIT = "0" * 40


class LintCase(BaseModel):
    arguments: list[str] = Field(description="Arguments after `rulepack lint`.")
    exit_code: int = Field(description="The released exit code.")


@pytest.fixture(
    params=[
        LintCase(arguments=["clean.py"], exit_code=0),
        LintCase(arguments=[], exit_code=1),
        LintCase(arguments=["--unknown-flag"], exit_code=2),
    ],
    ids=["clean", "findings", "usage-error"],
)
def lint_case(request: pytest.FixtureRequest) -> LintCase:
    return request.param


@pytest.fixture
def _clear_python_import_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.delenv("PYTHONHOME", raising=False)


@pytest.fixture(scope="package")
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
            "--local-checks",
        ],
        cwd=fresh_repository,
        check=True,
    )
    shutil.copy(
        SAMPLE_CHECKS / "rules/sample-error.yml",
        fresh_repository / "lint/rules/sample-error.yml",
    )
    return fresh_repository


@pytest.fixture
def frozen_consumer(tmp_path: Path) -> Path:
    """A committed consumer of released files, with one untracked violation."""
    source = tmp_path / "frozen-source"
    shutil.copytree(COMPATIBILITY_FIXTURES / "source", source)
    init_git_repository(source)
    commit = read_head_commit(source)

    consumer = tmp_path / "frozen-consumer"
    shutil.copytree(COMPATIBILITY_FIXTURES / "consumer", consumer)
    for name in (".rulepack.toml", "rulepack.lock"):
        artifact = consumer / name
        content = artifact.read_text(encoding="utf-8")
        content = content.replace(FROZEN_SOURCE_URL, source.as_uri())
        content = content.replace(FROZEN_COMMIT, commit)
        artifact.write_text(content, encoding="utf-8")
    init_git_repository(consumer)
    # Hooks report only uncommitted lines.
    shutil.copy(SAMPLE_ERROR, consumer / "violating.py")
    return consumer


@pytest.fixture
def run_hook(
    *, installed_wheel_executable: str, frozen_consumer: Path, tmp_path: Path
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(event: str, **payload: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [installed_wheel_executable, "hook", event],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(frozen_consumer), **payload}),
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def _write_unknown_config_key(frozen_consumer: Path) -> None:
    (frozen_consumer / ".rulepack.toml").write_text(
        'unknown_key = "boom"\n', encoding="utf-8"
    )
