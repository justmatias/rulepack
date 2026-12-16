import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.mark.usefixtures("_set_invalid_setting")
def test_hook_warns_and_exits_quietly_when_a_setting_is_invalid(
    *,
    tmp_path: Path,
    hook_event: str,
    invalid_setting_message: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=tmp_path, event=hook_event)

    assert (result.returncode, result.stdout) == (0, "")
    assert (
        result.stderr == f"rulepack hook: scan incomplete: {invalid_setting_message}\n"
    )
