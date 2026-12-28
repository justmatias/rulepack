import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack import cli

from .helpers import assert_operational_error


@pytest.mark.parametrize(
    "inspection_arguments",
    [
        ("lint", "--json"),
        ("config", "--rules"),
        ("config", "--rules", "--json"),
    ],
    ids=["lint-json", "config-rules-text", "config-rules-json"],
)
@pytest.mark.usefixtures("_fail_tool_launch")
def test_inspection_identifies_tool_when_launch_fails(
    *,
    inspection_arguments: tuple[str, ...],
    lint_sandbox: Path,
    tool_launch_error: OSError,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack(*inspection_arguments, working_directory=lint_sandbox)

    assert_operational_error(result, "ast-grep")
    assert str(tool_launch_error) in result.stderr


@pytest.mark.usefixtures("_fail_process_launch")
def test_lint_identifies_git_when_changed_files_cannot_be_listed(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack("lint", "--changed", "--json", working_directory=lint_sandbox)

    assert_operational_error(result, "failed to run git")


@pytest.mark.usefixtures("_deny_config_read")
def test_config_names_file_when_permission_is_denied(
    config_permission_error: PermissionError,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack("config", "--json")

    assert_operational_error(result, str(config_permission_error))


@pytest.mark.usefixtures("_raise_key_error_from_config")
def test_cli_propagates_key_error_when_command_has_a_bug() -> None:
    with pytest.raises(KeyError, match="unexpected-bug"):
        cli.main(["config"])


@pytest.mark.usefixtures("_feed_undecodable_payload")
def test_hook_stays_fail_open_when_stdin_cannot_be_decoded(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "rulepack hook: scan incomplete: 'utf-8' codec" in result.stderr


@pytest.mark.usefixtures("_feed_empty_payload", "_fail_hook_scan")
def test_hook_stays_fail_open_when_operational_error_occurs(
    hook_operational_error: Exception,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert str(hook_operational_error) in result.stderr
