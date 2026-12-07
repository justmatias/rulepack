import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.init.command import main as run_init_command
from tests.rulepack.init.helpers import TerminalInput, UnusableConfig


@pytest.fixture
def run_init(git_repository: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str, answer: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def run_init_in_terminal(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., int]:
    """Runs init in-process, with `answers` typed into a stdin that is a terminal."""
    monkeypatch.chdir(git_repository)

    def run(*arguments: str, answers: str) -> int:
        monkeypatch.setattr(sys, "stdin", TerminalInput(answers))
        return run_init_command(list(arguments))

    return run


@pytest.fixture(
    params=[
        ("default_stages: [pre-commit]\n", "has no top-level 'repos:' list"),
        ("repos:\n  - repo: a\nrepos:\n  - repo: b\n", "could not append"),
    ],
    ids=["no-repos", "repeated-repos"],
)
def unusable_pre_commit(
    request: pytest.FixtureRequest, git_repository: Path
) -> UnusableConfig:
    content, message = request.param
    path = git_repository / ".pre-commit-config.yaml"
    path.write_text(content, encoding="utf-8")
    return UnusableConfig(path=path, content=content, message=message)
