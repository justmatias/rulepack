import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers.integration import run_command

from .helpers import (
    ANTIGRAVITY_HOOKS,
    CoverageCase,
    HookFileCase,
    PostEditUnderStopCase,
    make_claude_hooks,
    remove_hook_event,
)

type RunDoctor = Callable[[], subprocess.CompletedProcess[str]]


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_documented_hook_file"
)
def test_doctor_passes_and_lists_manual_checks_when_setup_matches_docs(
    *, run_doctor: RunDoctor, documented_hook_file: HookFileCase
) -> None:
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout
    assert "rulepack hook post-edit`" in result.stdout
    assert "rulepack hook stop`" in result.stdout
    assert documented_hook_file.manual_check in result.stdout
    assert "CHECK delivery: Static checks cannot prove" in result.stdout
    assert result.stdout.endswith("0 failed, 2 to check by hand.\n")


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_passes_when_antigravity_file_has_non_table_top_level_keys(
    *,
    run_doctor: RunDoctor,
    git_repository: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(
        git_repository / ".agents" / "hooks.json",
        {"version": 1, **ANTIGRAVITY_HOOKS},
    )

    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout
    assert "PASS  Antigravity .agents/hooks.json PostToolUse:" in result.stdout
    assert "PASS  Antigravity .agents/hooks.json Stop:" in result.stdout


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_project_and_user_hooks"
)
def test_doctor_asks_to_check_events_when_project_and_user_files_register_them(
    *, run_doctor: RunDoctor, coverage_case: CoverageCase
) -> None:
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    for event, harness_event in (
        ("post-edit", coverage_case.post_edit_event),
        ("stop", coverage_case.stop_event),
    ):
        assert (
            f"CHECK {coverage_case.harness}: `rulepack hook {event}` is registered"
            f" more than once: {coverage_case.project_path}"
            f" {coverage_case.hook_set}{harness_event}, ~/{coverage_case.user_path}"
            f" {coverage_case.hook_set}{harness_event}."
        ) in result.stdout
    assert result.stdout.endswith("0 failed, 4 to check by hand.\n")


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_asks_to_check_when_only_one_event_is_registered(
    *, run_doctor: RunDoctor, missing_event_line: str
) -> None:
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert missing_event_line in result.stdout
    assert result.stdout.endswith("0 failed, 3 to check by hand.\n")


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_shows_commands_when_duplicates_in_one_file_differ(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook stop --min-severity hint"),
    )

    result = run_doctor()

    assert (
        "CHECK Claude Code: `rulepack hook stop` is registered more than once:"
        " .claude/settings.json PostToolUse (`rulepack hook stop --min-severity hint`),"
        " .claude/settings.json Stop (`rulepack hook stop`)."
    ) in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_counts_entries_when_their_places_read_the_same(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    write_hook_file: Callable[..., None],
) -> None:
    stop = {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
    write_hook_file(claude_settings_path, {"hooks": {"Stop": [stop, stop]}})

    result = run_doctor()

    assert (
        "`rulepack hook stop` is registered more than once:"
        " .claude/settings.json Stop 2 times."
    ) in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_counts_by_rulepack_event_when_stop_event_holds_both_commands(
    *, run_doctor: RunDoctor, post_edit_under_stop: PostEditUnderStopCase
) -> None:
    result = run_doctor()

    assert result.returncode == 1
    missing = "CHECK Claude Code: `rulepack hook post-edit` is not registered."
    assert (missing in result.stdout) is post_edit_under_stop.reported_missing


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_reports_no_missing_event_when_a_hook_file_is_unreadable(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    user_home: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(claude_settings_path, "{not json")
    write_hook_file(
        user_home / ".claude" / "settings.json",
        remove_hook_event(make_claude_hooks(), "PostToolUse"),
    )

    result = run_doctor()

    assert result.returncode == 1
    assert "is not registered" not in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_reports_no_missing_event_when_only_unknown_events_are_registered(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(
        claude_settings_path,
        remove_hook_event(
            make_claude_hooks(post_edit="rulepack hook postedit"), "Stop"
        ),
    )

    result = run_doctor()

    assert result.returncode == 1
    assert "is not registered" not in result.stdout


@pytest.mark.usefixtures(
    "_install_fake_rulepack",
    "_write_empty_config",
    "_write_claude_hooks",
    "_use_repository_as_home",
)
def test_doctor_reads_each_hook_file_once_when_project_is_home(
    run_doctor: RunDoctor,
) -> None:
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert result.stdout.count("rulepack hook post-edit`") == 1
    assert result.stdout.endswith("0 failed, 2 to check by hand.\n")


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_fails_with_fix_when_hook_is_broken(
    *, run_doctor: RunDoctor, broken_hooks_failure: str
) -> None:
    result = run_doctor()

    assert result.returncode == 1
    assert broken_hooks_failure in result.stdout


@pytest.mark.usefixtures("_write_empty_config", "_write_claude_hooks")
def test_doctor_shows_tilde_path_when_user_hook_file_is_invalid(
    *, run_doctor: RunDoctor, user_home: Path, write_hook_file: Callable[..., None]
) -> None:
    write_hook_file(user_home / ".codex" / "hooks.json", "{not json")

    result = run_doctor()

    assert result.returncode == 1
    assert "FAIL  Codex ~/.codex/hooks.json: Cannot read hooks:" in result.stdout


@pytest.mark.usefixtures("_patch_tool_directories", "_write_empty_config")
def test_doctor_checks_rulepack_when_the_hook_command_is_chained(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="ruff format . && rulepack hook post-edit"),
    )

    result = run_doctor()

    assert result.returncode == 1
    assert "PostToolUse: 'rulepack' is not on this shell's PATH." in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_fails_when_no_command_hook_runs_rulepack(
    *,
    run_doctor: RunDoctor,
    claude_settings_path: Path,
    write_hook_file: Callable[..., None],
) -> None:
    write_hook_file(
        claude_settings_path,
        {
            "hooks": {
                "Stop": [
                    {
                        "hooks": [
                            {"type": "command", "command": "other"},
                            {"type": "prompt", "command": "rulepack hook stop"},
                        ]
                    }
                ]
            }
        },
    )

    result = run_doctor()

    assert result.returncode == 1
    assert "FAIL  hooks: No agent hook file registers `rulepack hook`." in result.stdout
    assert "CHECK" not in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_claude_hooks")
def test_doctor_fails_when_project_has_no_config_or_personal_rules(
    run_doctor: RunDoctor,
) -> None:
    result = run_doctor()

    assert result.returncode == 1
    assert "FAIL  project: No .rulepack.toml or personal rules" in result.stdout


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_claude_hooks", "_write_personal_rule"
)
def test_doctor_passes_project_when_only_personal_rules_exist(
    *, run_doctor: RunDoctor, user_home: Path
) -> None:
    result = run_doctor()

    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    assert result.returncode == 0, result.stdout
    assert f"PASS  project: Hooks scan with {rules}." in result.stdout


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_claude_hooks")
def test_doctor_fails_when_project_config_is_invalid(
    *, run_doctor: RunDoctor, write_config: Callable[..., Path]
) -> None:
    write_config("[hooks]\nunknown = 3\n")

    result = run_doctor()

    assert result.returncode == 1
    assert "FAIL  project: " in result.stdout


@pytest.mark.usefixtures(
    "_set_cp1252_terminal_encoding", "_write_empty_config", "_write_non_ascii_hook"
)
def test_doctor_escapes_a_hook_command_when_stdout_cannot_encode_it(
    git_repository: Path,
) -> None:
    """Uses a process to cover the real `PYTHONIOENCODING` handling."""
    completed = run_command(
        [sys.executable, "-m", "rulepack", "hook", "doctor"], git_repository
    )

    assert "Traceback" not in completed.stderr
    assert r"rulepack hook post-edit \u65e5\u672c" in completed.stdout
