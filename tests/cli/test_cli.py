import subprocess
from collections.abc import Callable
from importlib import metadata

import pytest

from rulepack import cli


def test_prints_package_version_when_called_with_version_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_packs_prints_usage_when_called_without_a_subcommand(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs")

    assert completed.returncode == 2
    assert (
        "Usage: rulepack packs [OPTIONS] COMMAND" in completed.stdout + completed.stderr
    )
