import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.engine.run import find_tool


def test_find_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(find_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


@pytest.mark.usefixtures("_patch_tool_directories")
def test_find_tool_returns_the_tool_on_path_when_none_is_bundled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_path = tmp_path / "bin"
    on_path.mkdir()
    tool = on_path / "ast-grep.exe"
    tool.touch(mode=0o755)
    monkeypatch.setenv("PATH", str(on_path))

    assert Path(find_tool("ast-grep.exe")) == tool
