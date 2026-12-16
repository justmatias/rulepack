import sys
from importlib import metadata
from pathlib import Path

import pytest

from tests import run_command


@pytest.mark.usefixtures("_set_invalid_setting")
def test_init_exits_2_before_writing_when_a_setting_is_invalid(
    tmp_path: Path, invalid_setting_message: str
) -> None:
    config = tmp_path / ".rulepack.toml"
    assert not config.exists()

    completed = run_command([sys.executable, "-m", "rulepack", "init"], tmp_path)

    assert (completed.returncode, completed.stdout) == (2, "")
    assert completed.stderr == f"rulepack: {invalid_setting_message}\n"
    assert not config.exists()


@pytest.mark.usefixtures("_set_invalid_setting")
def test_direct_lint_exits_2_when_a_setting_is_invalid(
    tmp_path: Path, invalid_setting_message: str
) -> None:
    completed = run_command([sys.executable, "-m", "rulepack.cli.lint"], tmp_path)

    assert (completed.returncode, completed.stdout) == (2, "")
    assert completed.stderr == f"rulepack lint: {invalid_setting_message}\n"


@pytest.mark.usefixtures("_set_invalid_setting")
def test_version_prints_version_when_a_setting_is_invalid(tmp_path: Path) -> None:
    completed = run_command([sys.executable, "-m", "rulepack", "version"], tmp_path)

    assert (completed.returncode, completed.stderr) == (0, "")
    assert completed.stdout == f"rulepack {metadata.version('rulepack')}\n"
