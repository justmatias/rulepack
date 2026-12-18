import subprocess
import sys
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest

from .helpers import UnconfirmedRun


@pytest.fixture
def run_init(git_repository: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str, answer: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture(params=[(), ("--local-checks",)], ids=["fresh", "local"])
def init_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(
    params=[
        UnconfirmedRun(flags=("--dry-run",), answer="", exit_code=0),
        UnconfirmedRun(flags=(), answer="n\n", exit_code=1),
    ],
    ids=["dry-run", "declined"],
)
def unconfirmed_run(request: pytest.FixtureRequest) -> UnconfirmedRun:
    return request.param


@pytest.fixture
def _confirm_in_terminal(git_repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(git_repository)
    terminal = StringIO("y\n")
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stdin", terminal)
