import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from syrupy.assertion import SnapshotAssertion

from tests.e2e.helpers import CliProject
from tests.helpers.integration import run_command
from tests.helpers.pure import make_claude_hooks


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_claude_hooks"
)
def test_doctor_exits_zero_and_prints_each_check_when_setup_matches_docs(
    git_project: CliProject, cli_snapshot: SnapshotAssertion
) -> None:
    result = git_project.run("hook", "doctor")

    assert result.returncode == 0, result.stdout
    assert result.stdout == cli_snapshot


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_exits_one_and_prints_the_fix_when_a_hook_is_broken(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
    cli_snapshot: SnapshotAssertion,
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks(matcher="Write"))

    result = git_project.run("hook", "doctor")

    assert result.returncode == 1
    assert result.stdout == cli_snapshot


@pytest.mark.usefixtures("_set_cp1252_terminal_encoding", "_write_empty_config")
def test_doctor_escapes_a_hook_command_when_stdout_cannot_encode_it(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    """Uses a process to cover the real `PYTHONIOENCODING` handling."""
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook post-edit 日本"),
    )

    completed = run_command(
        command=[sys.executable, "-m", "rulepack", "hook", "doctor"],
        cwd=git_project.root,
    )

    assert completed.returncode == 0, completed.stderr
    assert "Traceback" not in completed.stderr
    assert r"rulepack hook post-edit \u65e5\u672c" in completed.stdout
