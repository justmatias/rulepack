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


def test_prints_package_version_when_called_with_version_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["version"]) == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"
