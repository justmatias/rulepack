import json
import sys

import pytest

from tests.e2e.helpers import CliProject
from tests.helpers.integration import run_command
from tests.helpers.pure import make_claude_hooks


@pytest.mark.usefixtures(
    "_install_fake_rulepack", "_write_empty_config", "_write_claude_hooks"
)
def test_doctor_exits_zero_and_prints_each_check_when_setup_matches_docs(
    git_project: CliProject,
) -> None:
    result = git_project.run("hook", "doctor")

    assert result.returncode == 0, result.stdout
    assert "PASS  Claude Code .claude/settings.json Stop:" in result.stdout
    assert "CHECK delivery: Static checks cannot prove" in result.stdout
    assert result.stdout.endswith("0 failed, 2 to check by hand.\n")


@pytest.mark.usefixtures("_install_fake_rulepack", "_write_empty_config")
def test_doctor_exits_one_and_prints_the_fix_when_a_hook_is_broken(
    git_project: CliProject,
) -> None:
    git_project.write_text(
        ".claude/settings.json", json.dumps(make_claude_hooks(matcher="Write"))
    )

    result = git_project.run("hook", "doctor")

    assert result.returncode == 1
    assert (
        "FAIL  Claude Code .claude/settings.json PostToolUse: Matcher 'Write' misses"
        in result.stdout
    )


@pytest.mark.usefixtures("_set_cp1252_terminal_encoding", "_write_empty_config")
def test_doctor_escapes_a_hook_command_when_stdout_cannot_encode_it(
    git_project: CliProject,
) -> None:
    """Uses a process to cover the real `PYTHONIOENCODING` handling."""
    git_project.write_text(
        ".claude/settings.json",
        json.dumps(make_claude_hooks(post_edit="rulepack hook post-edit 日本")),
    )

    completed = run_command(
        [sys.executable, "-m", "rulepack", "hook", "doctor"], git_project.root
    )

    assert "Traceback" not in completed.stderr
    assert r"rulepack hook post-edit \u65e5\u672c" in completed.stdout
