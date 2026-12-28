import json
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand

from .helpers import make_claude_hooks
from .install_helpers import ScopeCase, ScopePaths, render
from .uninstall_helpers import RemovalCase


@pytest.mark.usefixtures("_write_populated_settings")
def test_uninstall_restores_the_file_when_run_after_install(
    *,
    run_install: RunCommand,
    run_uninstall: RunCommand,
    settings_path: Path,
    populated_text: str,
) -> None:
    run_install()
    assert settings_path.read_bytes() != populated_text.encode()

    first = run_uninstall()

    assert first.returncode == 0, first.stderr
    assert "Removed `rulepack hook" in first.stdout
    assert settings_path.read_bytes() == populated_text.encode()

    second = run_uninstall()

    assert second.returncode == 0, second.stderr
    assert "Nothing to remove from" in second.stdout
    assert settings_path.read_bytes() == populated_text.encode()


def test_uninstall_writes_nothing_when_there_is_no_settings_file(
    *, run_uninstall: RunCommand, settings_path: Path
) -> None:
    assert not settings_path.exists()

    result = run_uninstall()

    assert result.returncode == 0, result.stderr
    assert "Nothing to remove from" in result.stdout
    assert "Still to do" not in result.stdout
    assert not settings_path.exists()


@pytest.mark.usefixtures("_write_removal_settings")
def test_uninstall_removes_only_rulepack_hooks_when_others_share_the_file(
    *,
    run_uninstall_claude: RunCommand,
    claude_settings_path: Path,
    removal_case: RemovalCase,
) -> None:
    before = claude_settings_path.read_text(encoding="utf-8")
    assert before == render(removal_case.before)

    result = run_uninstall_claude()

    assert result.returncode == 0, result.stderr
    assert claude_settings_path.read_text(encoding="utf-8") == render(
        removal_case.after
    )
    assert "hook doctor" not in result.stdout


@pytest.mark.usefixtures("_write_chained_hook")
def test_uninstall_keeps_the_command_when_it_is_chained(
    *,
    run_uninstall_claude: RunCommand,
    claude_settings_path: Path,
    chained_command: str,
) -> None:
    before = json.loads(claude_settings_path.read_text(encoding="utf-8"))["hooks"]
    assert before.keys() == {"PostToolUse", "Stop"}
    assert before["PostToolUse"][0]["hooks"][0]["command"] == chained_command

    result = run_uninstall_claude()

    assert result.returncode == 0, result.stderr
    assert (
        f"`{chained_command}` in .claude/settings.json under PostToolUse"
        in result.stdout
    )
    written = json.loads(claude_settings_path.read_text(encoding="utf-8"))
    assert written["hooks"] == {"PostToolUse": before["PostToolUse"]}


@pytest.mark.usefixtures("_write_claude_hooks", "_write_local_hooks")
def test_uninstall_cleans_both_files_when_claude_project_has_local_settings(
    *,
    run_uninstall_claude: RunCommand,
    claude_settings_path: Path,
    claude_local_settings_path: Path,
) -> None:
    paths = (claude_settings_path, claude_local_settings_path)
    assert all("rulepack" in path.read_text(encoding="utf-8") for path in paths)

    result = run_uninstall_claude()

    assert result.returncode == 0, result.stderr
    assert "from .claude/settings.json." in result.stdout
    assert "from .claude/settings.local.json." in result.stdout
    assert [json.loads(path.read_text(encoding="utf-8")) for path in paths] == [{}, {}]


def test_uninstall_changes_nothing_when_settings_file_is_broken(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path, broken_text: str
) -> None:
    assert claude_settings_path.read_bytes() == broken_text.encode()

    result = run_uninstall_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert claude_settings_path.read_bytes() == broken_text.encode()


@pytest.mark.usefixtures("_write_claude_hooks", "_write_broken_local_settings")
def test_uninstall_changes_nothing_when_another_file_in_scope_is_broken(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path
) -> None:
    before = claude_settings_path.read_bytes()

    result = run_uninstall_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.local.json" in result.stderr
    assert "No file was changed." in result.stderr
    assert claude_settings_path.read_bytes() == before


@pytest.mark.usefixtures("_write_claude_hooks")
def test_uninstall_writes_nothing_when_dry_run(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path
) -> None:
    before = claude_settings_path.read_bytes()

    result = run_uninstall_claude("--dry-run")

    assert result.returncode == 0, result.stderr
    assert f"Would write {claude_settings_path}:" in result.stdout
    assert "+++ .claude/settings.json" in result.stdout
    assert "Removed" not in result.stdout
    assert claude_settings_path.read_bytes() == before


def test_uninstall_warns_when_the_other_scope_keeps_hooks(
    *,
    run_install_claude: RunCommand,
    run_uninstall_claude: RunCommand,
    scope_case: ScopeCase,
    scope_settings_paths: ScopePaths,
) -> None:
    chosen_path, other_path = (
        scope_settings_paths.chosen,
        scope_settings_paths.other,
    )
    run_install_claude(*scope_case.other_arguments)
    run_install_claude(*scope_case.arguments)
    other_before = other_path.read_bytes()
    assert "rulepack" in chosen_path.read_text(encoding="utf-8")

    result = run_uninstall_claude(*scope_case.arguments)

    assert result.returncode == 0, result.stderr
    assert (
        "`rulepack hook stop` is still registered in"
        f" {scope_case.other_path} under Stop" in result.stderr
    )
    assert "rulepack" not in chosen_path.read_text(encoding="utf-8")
    assert other_path.read_bytes() == other_before
    again = run_uninstall_claude(*scope_case.other_arguments)
    assert "Removed `rulepack hook post-edit`" in again.stdout


@pytest.mark.usefixtures("_write_broken_local_settings")
def test_uninstall_warns_when_the_other_scope_cannot_be_read(
    run_uninstall_claude: RunCommand,
) -> None:
    result = run_uninstall_claude("--global")

    assert result.returncode == 0, result.stderr
    assert "Cannot read .claude/settings.local.json" in result.stderr


@pytest.mark.usefixtures("_use_repository_as_home", "_write_claude_hooks")
def test_uninstall_does_not_warn_when_the_project_is_the_home_directory(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path
) -> None:
    assert "rulepack" in claude_settings_path.read_text(encoding="utf-8")

    result = run_uninstall_claude("--global")

    assert result.returncode == 0
    assert result.stderr == ""
    assert claude_settings_path.read_text(encoding="utf-8").strip() == "{}"


def test_uninstall_exits_with_usage_error_when_harness_is_not_exactly_one(
    *, run_rulepack: RunCommand, git_repository: Path, harness_arguments: list[str]
) -> None:
    result = run_rulepack(
        "hook", "uninstall", *harness_arguments, working_directory=git_repository
    )

    assert result.returncode == 2
    assert "claude, codex, cursor, antigravity" in result.stderr
    assert [path.name for path in git_repository.iterdir()] == [".git"]


@pytest.mark.usefixtures("_link_claude_settings")
def test_uninstall_keeps_the_link_when_settings_file_is_a_symlink(
    *,
    run_uninstall_claude: RunCommand,
    claude_settings_path: Path,
    claude_settings_target: Path,
) -> None:
    before = json.loads(claude_settings_target.read_text(encoding="utf-8"))
    assert before == make_claude_hooks()

    result = run_uninstall_claude()

    assert result.returncode == 0, result.stderr
    assert claude_settings_path.is_symlink()
    assert json.loads(claude_settings_target.read_text(encoding="utf-8")) == {}


@pytest.mark.usefixtures(
    "_write_claude_hooks", "_write_local_hooks", "_patch_rename_to_fail"
)
def test_uninstall_tries_every_file_when_one_cannot_be_written(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path
) -> None:
    before = claude_settings_path.read_bytes()

    result = run_uninstall_claude()

    assert result.returncode == 1
    assert "Cannot write .claude/settings.json: rename denied" in result.stderr
    assert "Cannot write .claude/settings.local.json: rename denied" in result.stderr
    assert claude_settings_path.read_bytes() == before
