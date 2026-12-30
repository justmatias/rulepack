from collections.abc import Callable
from pathlib import Path

import pytest
from syrupy.assertion import SnapshotAssertion

from tests.e2e.helpers import CliProject
from tests.helpers.pure import make_claude_hooks


def test_uninstall_restores_the_file_when_run_after_install(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    populated_settings_text: str,
    cli_snapshot: SnapshotAssertion,
) -> None:
    git_project.run("hook", "install", "--harness", "claude")
    assert claude_settings_path.read_bytes() != populated_settings_text.encode()

    first = git_project.run("hook", "uninstall", "--harness", "claude")

    assert first.returncode == 0, first.stderr
    assert first.stdout == cli_snapshot(name="first")
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()

    second = git_project.run("hook", "uninstall", "--harness", "claude")

    assert second.returncode == 0, second.stderr
    assert second.stdout == cli_snapshot(name="second")
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()


@pytest.mark.usefixtures("_write_broken_claude_settings")
def test_uninstall_changes_nothing_when_settings_file_is_broken(
    git_project: CliProject, claude_settings_path: Path
) -> None:
    result = git_project.run("hook", "uninstall", "--harness", "claude")

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert "No file was changed." in result.stderr
    assert claude_settings_path.read_bytes() == b"{not json"


@pytest.mark.usefixtures("_write_claude_hooks")
def test_uninstall_writes_nothing_when_dry_run(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    cli_snapshot: SnapshotAssertion,
) -> None:
    before = claude_settings_path.read_bytes()

    result = git_project.run("hook", "uninstall", "--harness", "claude", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert result.stdout == cli_snapshot
    assert claude_settings_path.read_bytes() == before


def test_uninstall_exits_with_usage_error_when_harness_is_not_exactly_one(
    git_project: CliProject, harness_arguments: list[str]
) -> None:
    result = git_project.run("hook", "uninstall", *harness_arguments)

    assert result.returncode == 2
    assert "claude, codex, cursor, antigravity" in result.stderr
    assert [path.name for path in git_project.root.iterdir()] == [".git"]


@pytest.mark.usefixtures("_write_claude_hooks", "_patch_rename_to_fail")
def test_uninstall_tries_every_file_when_one_cannot_be_written(
    *,
    git_project: CliProject,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    local_settings = claude_settings_path.parent / "settings.local.json"
    write_hook_file(local_settings, make_claude_hooks())
    before = claude_settings_path.read_bytes()

    result = git_project.run("hook", "uninstall", "--harness", "claude")

    assert result.returncode == 1
    assert "Cannot write .claude/settings.json: rename denied" in result.stderr
    assert "Cannot write .claude/settings.local.json: rename denied" in result.stderr
    assert claude_settings_path.read_bytes() == before
