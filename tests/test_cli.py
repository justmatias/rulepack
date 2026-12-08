import sys
from importlib import metadata
from pathlib import Path

import pytest

from rulepack import cli

from .helpers import run_command


def test_prints_package_version_when_called_with_version_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_prints_package_version_when_called_with_version_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["version"]) == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_lists_usage_when_called_with_help_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--help"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.startswith("usage: rulepack")


def test_skips_package_metadata_when_showing_help(
    repository_root: Path, help_arguments: list[str]
) -> None:
    script = (
        "import runpy, sys\n"
        "try:\n"
        "    runpy.run_module('rulepack', run_name='__main__')\n"
        "finally:\n"
        "    assert 'importlib.metadata' not in sys.modules\n"
    )
    completed = run_command(
        [sys.executable, "-c", script, *help_arguments], repository_root
    )
    assert completed.returncode == 0, completed.stderr


def test_leaves_lint_cli_unloaded_when_importing_hook_cli(
    repository_root: Path,
) -> None:
    script = (
        "import sys\n"
        "import rulepack.hook.cli\n"
        "assert 'rulepack.lint.cli' not in sys.modules\n"
    )
    completed = run_command([sys.executable, "-c", script], repository_root)
    assert completed.returncode == 0, completed.stderr
