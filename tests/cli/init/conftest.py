import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest


@pytest.fixture
def run_init(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    return partial(run_rulepack, "init", working_directory=git_repository)


@pytest.fixture(params=[(), ("--local-checks",)], ids=["fresh", "local"])
def init_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param
