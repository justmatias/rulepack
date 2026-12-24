import os
import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.engine import locate_tool
from rulepack.engine.process import run_tool


def test_locate_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(locate_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


@pytest.mark.usefixtures("_patch_tool_directories")
def test_locate_tool_returns_the_tool_on_path_when_none_is_bundled(
    tool_directory: Path,
) -> None:
    tool = tool_directory / "ast-grep.exe"
    tool.touch(mode=0o755)

    assert Path(locate_tool("ast-grep.exe")) == tool


def test_run_tool_puts_the_base_prefix_first_when_it_starts_a_child(
    print_path_command: list[str], tmp_path: Path
) -> None:
    completed = run_tool(command=print_path_command, root=tmp_path)

    assert completed.stdout.strip().split(os.pathsep)[0] == sys.base_prefix


@pytest.mark.usefixtures("_unset_path")
def test_run_tool_passes_only_the_base_prefix_when_path_is_unset(
    print_path_command: list[str], tmp_path: Path
) -> None:
    completed = run_tool(command=print_path_command, root=tmp_path)

    assert completed.stdout.strip() == sys.base_prefix
