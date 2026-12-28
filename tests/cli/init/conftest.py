from functools import partial
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


@pytest.fixture
def run_init(*, run_rulepack: RunCommand, git_repository: Path) -> RunCommand:
    return partial(run_rulepack, "init", working_directory=git_repository)
