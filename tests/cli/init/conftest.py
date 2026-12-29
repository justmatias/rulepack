from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


@pytest.fixture
def run_init(*, run_rulepack: RunCommand, git_repository: Path) -> RunCommand:
    return partial(run_rulepack, "init", working_directory=git_repository)


@pytest.fixture
def outside_target(tmp_path: Path) -> Path:
    return tmp_path / "outside-target"


@pytest.fixture
def link_to_outside(
    git_repository: Path, outside_target: Path
) -> Callable[[str], Path]:
    def create(relative_path: str) -> Path:
        link = git_repository / relative_path
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(outside_target)
        except OSError:
            pytest.skip(reason="this system cannot create symlinks")
        return link

    return create
