import sys
from importlib import metadata
from pathlib import Path

import pytest

from rulepack.cli import main

from .helpers import run_command


def test_prints_package_version_when_called_with_version_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_version_command_prints_package_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["version"]) == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_lists_usage_when_called_with_help_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.startswith("usage: rulepack")


@pytest.mark.parametrize("arguments", [["--help"], ["version", "--help"]])
def test_help_does_not_import_package_metadata(
    repository_root: Path, arguments: list[str]
) -> None:
    script = (
        "import runpy, sys\n"
        "try:\n"
        "    runpy.run_module('rulepack', run_name='__main__')\n"
        "finally:\n"
        "    assert 'importlib.metadata' not in sys.modules\n"
    )
    completed = run_command(
        [sys.executable, "-c", script, *arguments], repository_root
    )
    assert completed.returncode == 0, completed.stderr
