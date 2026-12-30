import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from syrupy.assertion import SnapshotAssertion

from tests.e2e.helpers import RunCommand


def test_install_writes_only_once_when_run_twice(
    *, run_install_claude: RunCommand, claude_settings_path: Path
) -> None:
    assert not claude_settings_path.exists()

    first = run_install_claude()
    written = claude_settings_path.read_bytes()
    second = run_install_claude()

    assert (first.returncode, second.returncode) == (0, 0)
    assert "Added `rulepack hook post-edit`" in first.stdout
    assert "Nothing to add to" in second.stdout
    assert claude_settings_path.read_bytes() == written


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_has_no_failures_when_hooks_are_installed(
    *,
    run_install_claude: RunCommand,
    run_doctor: Callable[[], subprocess.CompletedProcess[str]],
    claude_settings_path: Path,
) -> None:
    assert run_doctor().returncode == 1
    assert not claude_settings_path.exists()

    run_install_claude()
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout


@pytest.mark.usefixtures("_write_broken_claude_settings")
def test_install_prints_the_entry_when_settings_file_is_broken(
    *, run_install_claude: RunCommand, claude_settings_path: Path
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert ".claude/settings.json was not changed." in result.stderr
    printed = result.stdout.removeprefix("Add this to .claude/settings.json by hand:\n")
    assert json.loads(printed)["hooks"].keys() == {"PostToolUse", "Stop"}
    assert claude_settings_path.read_bytes() == b"{not json"


@pytest.mark.usefixtures("_write_empty_settings", "_patch_rename_to_fail")
def test_install_prints_the_entry_when_the_file_cannot_be_written(
    *, run_install_claude: RunCommand, claude_settings_path: Path
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot write .claude/settings.json: rename denied" in result.stderr
    assert "rulepack hook stop" in result.stdout
    assert claude_settings_path.read_text(encoding="utf-8") == "{}"


def test_install_warns_when_the_user_scope_registers_the_event(
    run_install_claude: RunCommand,
) -> None:
    run_install_claude("--global")

    result = run_install_claude()

    assert result.returncode == 0, result.stderr
    assert (
        "`rulepack hook stop` is also registered in ~/.claude/settings.json under Stop"
        in result.stderr
    )


def test_install_writes_nothing_when_dry_run(
    *,
    run_install_claude: RunCommand,
    claude_settings_path: Path,
    git_repository: Path,
    user_home: Path,
    snapshot: SnapshotAssertion,
) -> None:
    project = run_install_claude("--dry-run")
    user = run_install_claude("--dry-run", "--global")

    assert (project.returncode, user.returncode) == (0, 0)
    assert project.stdout.replace(
        str(claude_settings_path), "<CLAUDE_SETTINGS>"
    ) == snapshot(name="project")
    user_settings_path = user_home / ".claude" / "settings.json"
    assert user.stdout.replace(
        str(user_settings_path), "<USER_CLAUDE_SETTINGS>"
    ) == snapshot(name="user")
    assert [path.name for path in git_repository.iterdir()] == [".git"]
    assert not user_home.exists()


def test_install_diffs_only_added_lines_when_dry_run_on_populated_file(
    *,
    run_install_claude: RunCommand,
    claude_settings_path: Path,
    populated_settings_text: str,
) -> None:
    result = run_install_claude("--dry-run")

    added = [line for line in result.stdout.splitlines() if line.startswith("+")]
    assert any('"command": "rulepack hook stop"' in line for line in added)
    assert '-    "model": "opus"' not in result.stdout
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()


def test_install_exits_with_usage_error_when_harness_is_not_exactly_one(
    *,
    run_rulepack: RunCommand,
    git_repository: Path,
    user_home: Path,
    harness_arguments: list[str],
) -> None:
    result = run_rulepack(
        "hook", "install", *harness_arguments, working_directory=git_repository
    )

    assert result.returncode == 2
    assert "claude, codex, cursor, antigravity" in result.stderr
    assert [path.name for path in git_repository.iterdir()] == [".git"]
    assert not user_home.exists()
