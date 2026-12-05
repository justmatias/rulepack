import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import run_command
from tests.rulepack.helpers import init_git_repository, run_git


@pytest.fixture
def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


@pytest.fixture
def run_rulepack(
    repository_root: Path,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        command: str, *arguments: str, working_directory: Path = repository_root
    ) -> subprocess.CompletedProcess[str]:
        return run_command(
            [sys.executable, "-m", "rulepack", command, *arguments], working_directory
        )

    return run


@pytest.fixture
def git_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repository"
    (repository / ".git").mkdir(parents=True)
    return repository


@pytest.fixture
def write_config(git_repository: Path) -> Callable[..., Path]:
    def write(content: str, name: str = ".rulepack.toml") -> Path:
        path = git_repository / name
        path.write_text(content, encoding="utf-8")
        return path

    return write


@pytest.fixture
def commit() -> Callable[..., None]:
    def run(repository: Path, message: str = "change") -> None:
        run_git(repository, "add", "--all")
        run_git(repository, "commit", "--quiet", "-m", message)

    return run


@pytest.fixture
def lint_sandbox(sample_repository: Path, tmp_path: Path) -> Path:
    """A committed git repo with the sample checks, fixtures and config."""
    sandbox = tmp_path / "sandbox"
    shutil.copytree(
        sample_repository, sandbox, ignore=shutil.ignore_patterns("__pycache__")
    )
    return init_git_repository(sandbox)


@pytest.fixture
def _patch_tool_directories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make rulepack look for its installed tools in a folder that has none."""
    monkeypatch.setattr("sysconfig.get_path", lambda _name: str(tmp_path))
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))


@pytest.fixture
def _write_broken_rule(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )
