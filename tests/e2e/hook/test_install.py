import json
from collections.abc import Callable
from pathlib import Path

import pytest
from syrupy.assertion import SnapshotAssertion

from tests.e2e.helpers import CliProject


def test_install_writes_only_once_when_run_twice(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    cli_snapshot: SnapshotAssertion,
) -> None:
    assert not claude_settings_path.exists()

    first = git_project.run("hook", "install", "--harness", "claude")
    written = claude_settings_path.read_bytes()
    second = git_project.run("hook", "install", "--harness", "claude")

    assert (first.returncode, second.returncode) == (0, 0)
    assert first.stdout == cli_snapshot(name="first")
    assert second.stdout == cli_snapshot(name="second")
    assert claude_settings_path.read_bytes() == written


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_has_no_failures_when_hooks_are_installed(
    git_project: CliProject, claude_settings_path: Path
) -> None:
    assert git_project.run("hook", "doctor").returncode == 1
    assert not claude_settings_path.exists()

    git_project.run("hook", "install", "--harness", "claude")
    result = git_project.run("hook", "doctor")

    assert result.returncode == 0, result.stdout
    assert "0 failed" in result.stdout
    assert claude_settings_path.is_file()


@pytest.mark.usefixtures("_write_broken_claude_settings")
def test_install_prints_the_entry_when_settings_file_is_broken(
    git_project: CliProject, claude_settings_path: Path
) -> None:
    assert claude_settings_path.read_bytes() == b"{not json"

    result = git_project.run("hook", "install", "--harness", "claude")

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert ".claude/settings.json was not changed." in result.stderr
    printed = result.stdout.removeprefix("Add this to .claude/settings.json by hand:\n")
    assert json.loads(printed)["hooks"].keys() == {"PostToolUse", "Stop"}
    assert claude_settings_path.read_bytes() == b"{not json"


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_install_prints_the_entry_when_the_file_cannot_be_written(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_settings_path, "{}")
    assert claude_settings_path.read_text(encoding="utf-8") == "{}"

    result = git_project.run("hook", "install", "--harness", "claude")

    assert result.returncode == 1
    assert "Cannot write .claude/settings.json: rename denied" in result.stderr
    assert "rulepack hook stop" in result.stdout
    assert claude_settings_path.read_text(encoding="utf-8") == "{}"


def test_install_warns_when_the_user_scope_registers_the_event(
    git_project: CliProject,
    user_home: Path,
) -> None:
    settings = git_project.root / ".claude" / "settings.json"
    user_settings = user_home / ".claude" / "settings.json"
    assert not settings.exists()
    assert not user_settings.exists()

    installed = git_project.run("hook", "install", "--harness", "claude", "--global")
    user_before = user_settings.read_bytes()
    assert installed.returncode == 0, installed.stderr
    assert json.loads(user_before)["hooks"].keys() == {"PostToolUse", "Stop"}
    assert not settings.exists()

    result = git_project.run("hook", "install", "--harness", "claude")

    assert result.returncode == 0, result.stderr
    assert (
        "`rulepack hook stop` is also registered in ~/.claude/settings.json under Stop"
        in result.stderr
    )
    assert settings.is_file()
    assert user_settings.read_bytes() == user_before


def test_install_writes_nothing_when_dry_run(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    user_home: Path,
    cli_snapshot: SnapshotAssertion,
) -> None:
    assert not claude_settings_path.exists()
    assert not user_home.exists()

    project = git_project.run("hook", "install", "--harness", "claude", "--dry-run")
    user = git_project.run(
        "hook", "install", "--harness", "claude", "--dry-run", "--global"
    )

    assert (project.returncode, user.returncode) == (0, 0)
    assert project.stdout == cli_snapshot(name="project")
    assert user.stdout == cli_snapshot(name="user")
    assert [path.name for path in git_project.root.iterdir()] == [".git"]
    assert not claude_settings_path.exists()
    assert not user_home.exists()


def test_install_diffs_only_added_lines_when_dry_run_on_populated_file(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    populated_settings_text: str,
    cli_snapshot: SnapshotAssertion,
) -> None:
    assert claude_settings_path.read_text(encoding="utf-8") == populated_settings_text

    result = git_project.run("hook", "install", "--harness", "claude", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert result.stdout == cli_snapshot
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()


@pytest.mark.parametrize("command", ["install", "uninstall"])
def test_hook_exits_with_usage_error_when_harness_is_not_exactly_one(
    *,
    command: str,
    git_project: CliProject,
    user_home: Path,
    harness_arguments: list[str],
) -> None:
    result = git_project.run("hook", command, *harness_arguments)

    assert result.returncode == 2
    assert "claude, codex, cursor, antigravity" in result.stderr
    assert [path.name for path in git_project.root.iterdir()] == [".git"]
    assert not user_home.exists()
