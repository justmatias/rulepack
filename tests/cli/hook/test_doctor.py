import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import run_command

from .helpers import HookFileCase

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
    """Uses a process because only a real stdout has the cp1252 encoding."""
    completed = run_command(
        [sys.executable, "-m", "rulepack", "hook", "doctor"], git_repository
    )

    assert "Traceback" not in completed.stderr
    assert r"rulepack hook post-edit \u65e5\u672c" in completed.stdout
