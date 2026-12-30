import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers.integration import run_command

type RunDoctor = Callable[[], subprocess.CompletedProcess[str]]


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_claude_hooks"
)
def test_doctor_exits_zero_and_prints_each_check_when_setup_matches_docs(
    run_doctor: RunDoctor,
) -> None:
    result = run_doctor()

    assert result.returncode == 0, result.stdout
    assert "PASS  Claude Code .claude/settings.json Stop:" in result.stdout
    assert "CHECK delivery: Static checks cannot prove" in result.stdout
    assert result.stdout.endswith("0 failed, 2 to check by hand.\n")


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_narrow_matcher_hook"
)
def test_doctor_exits_one_and_prints_the_fix_when_a_hook_is_broken(
    run_doctor: RunDoctor,
) -> None:
    result = run_doctor()

    assert result.returncode == 1
    assert (
        "FAIL  Claude Code .claude/settings.json PostToolUse: Matcher 'Write' misses"
        in result.stdout
    )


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
