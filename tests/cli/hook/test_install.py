import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .install_helpers import FileState, InstallCase, ScopeCase, render

type RunInstall = Callable[..., subprocess.CompletedProcess[str]]


def test_install_writes_only_missing_hooks_when_run_twice(
    *, run_install: RunInstall, settings_path: Path, file_state: FileState
) -> None:
    before = settings_path.read_bytes() if settings_path.exists() else None
    assert before == (None if file_state.before is None else file_state.before.encode())

    first = run_install()

    assert first.returncode == 0, first.stderr
    assert settings_path.read_bytes() == file_state.after.encode()

    second = run_install()

    assert second.returncode == 0, second.stderr
    assert "Nothing to add to" in second.stdout
    assert settings_path.read_bytes() == file_state.after.encode()


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_has_no_failures_when_hooks_are_installed(
    *,
    run_install: RunInstall,
    run_doctor: Callable[[], subprocess.CompletedProcess[str]],
    settings_path: Path,
) -> None:
    assert run_doctor().returncode == 1
    assert not settings_path.exists()

    run_install()
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_blank_local_settings"
)
def test_doctor_has_no_failures_when_another_file_in_scope_is_blank(
    *,
    run_install_claude: RunInstall,
    run_doctor: Callable[[], subprocess.CompletedProcess[str]],
    claude_settings_path: Path,
) -> None:
    assert not claude_settings_path.exists()

    run_install_claude()
    result = run_doctor()

    assert claude_settings_path.exists()
    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout


def test_install_exits_with_usage_error_when_harness_is_not_exactly_one(
    *,
    run_rulepack: RunInstall,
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


def test_install_prints_the_entry_when_settings_file_is_broken(
    *, run_install_claude: RunInstall, claude_settings_path: Path, broken_text: str
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.json" in result.stderr
    assert ".claude/settings.json was not changed." in result.stderr
    printed = result.stdout.removeprefix("Add this to .claude/settings.json by hand:\n")
    assert json.loads(printed)["hooks"].keys() == {"PostToolUse", "Stop"}
    assert claude_settings_path.read_bytes() == broken_text.encode()


@pytest.mark.usefixtures("_write_broken_local_settings")
def test_install_changes_nothing_when_another_file_in_scope_is_broken(
    *, run_install_claude: RunInstall, claude_settings_path: Path
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.local.json" in result.stderr
    assert not claude_settings_path.exists()


@pytest.mark.usefixtures("_write_empty_settings", "_patch_rename_to_fail")
def test_install_prints_the_entry_when_the_file_cannot_be_written(
    *, run_install_claude: RunInstall, claude_settings_path: Path
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot write .claude/settings.json: rename denied" in result.stderr
    assert "rulepack hook stop" in result.stdout
    assert claude_settings_path.read_text(encoding="utf-8") == "{}"


@pytest.mark.usefixtures("_write_local_post_edit_under_stop")
def test_install_keeps_hook_when_registered_elsewhere_in_scope(
    *, run_install_claude: RunInstall, claude_settings_path: Path
) -> None:
    assert not claude_settings_path.exists()

    result = run_install_claude()

    assert result.returncode == 0, result.stderr
    assert (
        "`rulepack hook post-edit` is already registered in"
        " .claude/settings.local.json under Stop." in result.stdout
    )
    assert "`rulepack hook doctor`" in result.stdout
    assert "Added `rulepack hook stop` to .claude/settings.json." in result.stdout
    written = json.loads(claude_settings_path.read_text(encoding="utf-8"))
    assert written["hooks"].keys() == {"Stop"}


def test_install_warns_when_other_scope_registers_the_event(
    *, run_install_claude: RunInstall, scope_case: ScopeCase
) -> None:
    run_install_claude(*scope_case.other_arguments)

    result = run_install_claude(*scope_case.arguments)

    assert result.returncode == 0, result.stderr
    assert (
        "`rulepack hook stop` is also registered in"
        f" {scope_case.other_path} under Stop" in result.stderr
    )
    assert "Added `rulepack hook post-edit`" in result.stdout


@pytest.mark.usefixtures("_write_broken_local_settings")
def test_install_warns_when_the_other_scope_cannot_be_read(
    run_install_claude: RunInstall,
) -> None:
    result = run_install_claude("--global")

    assert result.returncode == 0, result.stderr
    assert "Cannot read .claude/settings.local.json" in result.stderr


@pytest.mark.usefixtures("_use_repository_as_home")
def test_install_does_not_warn_when_the_project_is_the_home_directory(
    run_install_claude: RunInstall,
) -> None:
    run_install_claude()

    result = run_install_claude("--global")

    assert result.returncode == 0
    assert result.stderr == ""
    assert "Nothing to add to" in result.stdout


def test_install_writes_nothing_when_dry_run(
    *,
    run_install_claude: RunInstall,
    claude_settings_path: Path,
    git_repository: Path,
    user_home: Path,
) -> None:
    project = run_install_claude("--dry-run")
    user = run_install_claude("--dry-run", "--global")

    assert (project.returncode, user.returncode) == (0, 0)
    assert f"Would write {claude_settings_path}:" in project.stdout
    assert '+        "matcher": "Edit|MultiEdit|Write",' in project.stdout
    assert "+++ ~/.claude/settings.json" in user.stdout
    assert "Still to do for Claude Code:" in project.stdout
    assert [path.name for path in git_repository.iterdir()] == [".git"]
    assert not user_home.exists()


def test_install_diffs_only_added_lines_when_dry_run_on_populated_file(
    *,
    run_install_claude: RunInstall,
    claude_settings_path: Path,
    claude_case: InstallCase,
) -> None:
    claude_settings_path.parent.mkdir()
    claude_settings_path.write_text(render(claude_case.populated), encoding="utf-8")

    result = run_install_claude("--dry-run")

    assert '+            "command": "rulepack hook stop"' in result.stdout
    assert '-  "model": "opus",' not in result.stdout
    assert claude_settings_path.read_text(encoding="utf-8") == render(
        claude_case.populated
    )


@pytest.mark.usefixtures("_write_claude_hooks", "_write_broken_local_settings")
def test_install_prints_no_entry_when_a_broken_file_hides_nothing_missing(
    run_install_claude: RunInstall,
) -> None:
    result = run_install_claude()

    assert result.returncode == 1
    assert "Cannot read .claude/settings.local.json" in result.stderr
    assert "Add this" not in result.stdout


@pytest.mark.usefixtures("_write_unknown_hook_event")
def test_install_adds_the_event_when_only_an_unknown_one_is_registered(
    *, run_install_claude: RunInstall, claude_settings_path: Path
) -> None:
    assert "rulepack hook post-edit" not in claude_settings_path.read_text(
        encoding="utf-8"
    )

    result = run_install_claude()

    assert result.returncode == 0, result.stderr
    written = claude_settings_path.read_text(encoding="utf-8")
    assert "rulepack hook postedit" in written
    assert "rulepack hook post-edit" in written
