import os
import subprocess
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


@pytest.mark.usefixtures("_patch_windows_tool_environment")
def test_run_tool_prepends_base_prefix_to_path_when_platform_is_windows(
    *, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}

    def fake_run(
        command: list[str], **options: object
    ) -> subprocess.CompletedProcess[str]:
        captured.update(options)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_tool(command=["ast-grep"], root=tmp_path)

    environment = captured["env"]
    assert isinstance(environment, dict)
    assert environment["PATH"] == f"{tmp_path / 'python'}{os.pathsep}existing"


@pytest.mark.usefixtures("_patch_windows_tool_environment_without_path")
def test_run_tool_sets_path_to_base_prefix_when_windows_path_is_missing(
    *, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}

    def fake_run(
        command: list[str], **options: object
    ) -> subprocess.CompletedProcess[str]:
        captured.update(options)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_tool(command=["ast-grep"], root=tmp_path)

    environment = captured["env"]
    assert isinstance(environment, dict)
    assert environment["PATH"] == str(tmp_path / "python")


def test_run_tool_inherits_environment_when_platform_is_not_windows(
    *, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}

    def fake_run(
        command: list[str], **options: object
    ) -> subprocess.CompletedProcess[str]:
        captured.update(options)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(subprocess, "run", fake_run)

    run_tool(command=["ast-grep"], root=tmp_path)

    assert captured["env"] is None
