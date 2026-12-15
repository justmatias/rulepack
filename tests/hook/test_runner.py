import math
import subprocess
from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.hook import lint_within_budget


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    lint_sandbox: Path,
) -> None:
    config = resolve_config(start=lint_sandbox)

    with pytest.raises(subprocess.TimeoutExpired, match="'rulepack lint' timed out"):
        lint_within_budget(config=config, arguments=[], started=-math.inf)
