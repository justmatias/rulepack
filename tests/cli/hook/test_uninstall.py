from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


def test_uninstall_restores_the_file_when_run_after_install(
    *,
    run_install_claude: RunCommand,
    run_uninstall_claude: RunCommand,
    claude_settings_path: Path,
    populated_settings_text: str,
) -> None:
    run_install_claude()
    assert claude_settings_path.read_bytes() != populated_settings_text.encode()

    first = run_uninstall_claude()

    assert first.returncode == 0, first.stderr
    assert "Removed `rulepack hook" in first.stdout
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()

    second = run_uninstall_claude()

    assert second.returncode == 0, second.stderr
    assert "Nothing to remove from" in second.stdout
    assert "Still to do" not in second.stdout
    assert claude_settings_path.read_bytes() == populated_settings_text.encode()


@pytest.mark.usefixtures("_write_broken_claude_settings")
def test_uninstall_changes_nothing_when_settings_file_is_broken(
    *, run_uninstall_claude: RunCommand, claude_settings_path: Path
) -> None:
    result = run_uninstall_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert "No file was changed." in result.stderr
    assert claude_settings_path.read_bytes() == b"{not json"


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


def test_uninstall_exits_with_usage_error_when_harness_is_not_exactly_one(
    *, run_rulepack: RunCommand, git_repository: Path, harness_arguments: list[str]
) -> None:
    result = run_rulepack(
        "hook", "uninstall", *harness_arguments, working_directory=git_repository
    )

    assert result.returncode == 2
    assert "claude, codex, cursor, antigravity" in result.stderr
    assert [path.name for path in git_repository.iterdir()] == [".git"]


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
