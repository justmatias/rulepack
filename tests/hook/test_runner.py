import math
import subprocess
from pathlib import Path

import pytest

from rulepack.hook import HookInput, HookRunner


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    lint_sandbox: Path,
) -> None:
    runner = HookRunner(event="stop", started=-math.inf)
    request = HookInput(
        directory=lint_sandbox, paths=[], session_id="", continuation=False
    )

    with pytest.raises(subprocess.TimeoutExpired, match="'rulepack lint' timed out"):
        list(runner.scan(request))
