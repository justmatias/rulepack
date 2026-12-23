import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def run_init(git_repository: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture(params=[(), ("--local-checks",)], ids=["fresh", "local"])
def init_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param
