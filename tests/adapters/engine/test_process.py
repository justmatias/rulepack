import os
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine import locate_tool, run_tool
from rulepack.core.errors import LintError
from rulepack.core.shared import apply_deadline


@pytest.mark.usefixtures("_empty_path")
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


def test_run_tool_normalizes_the_output_when_it_has_crlf_or_invalid_utf8(
    tmp_path: Path,
) -> None:
    script = r"import sys; sys.stdout.buffer.write(b'a\r\n\xff')"

    completed = run_tool(command=[sys.executable, "-c", script], root=tmp_path)

    assert completed.stdout == "a\n\ufffd"


@pytest.mark.usefixtures("_set_ast_grep_timeout", "_time_out_subprocess")
def test_run_tool_fails_when_the_tool_outlives_the_setting(
    print_path_command: list[str], tmp_path: Path
) -> None:
    with pytest.raises(LintError, match=r"^ast-grep -c timed out after 12.5s$"):
        run_tool(command=print_path_command, root=tmp_path)


@pytest.mark.usefixtures("_time_out_subprocess")
def test_run_tool_shortens_the_timeout_when_a_deadline_is_active(
    *, print_path_command: list[str], tmp_path: Path, frozen_clock: Callable[[], float]
) -> None:
    with (
        apply_deadline(103.0, clock=frozen_clock),
        pytest.raises(LintError, match=r"^ast-grep -c timed out after 3s$"),
    ):
        run_tool(command=print_path_command, root=tmp_path)


def test_run_tool_names_the_tool_when_it_cannot_be_launched(
    tmp_path: Path,
) -> None:
    unlaunchable = tmp_path / "unlaunchable-ast-grep"
    unlaunchable.mkdir()

    with pytest.raises(LintError, match=r"^failed to run '.*unlaunchable-ast-grep': "):
        run_tool(command=[str(unlaunchable), "scan"], root=tmp_path)
