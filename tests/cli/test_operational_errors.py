import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack import cli
from rulepack.config import ConfigError
from rulepack.packs import fetch

from .helpers import assert_operational_error


def test_lint_preserves_directory_when_used_as_sarif_destination(
    *,
    lint_sandbox: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert tmp_path.is_dir()
    result = run_rulepack(
        "lint", "--sarif", str(tmp_path), working_directory=lint_sandbox
    )

    assert_operational_error(result, str(tmp_path))
    assert tmp_path.is_dir()


def test_lint_names_destination_when_sarif_write_fails(
    *,
    lint_sandbox: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    report = tmp_path / "report.sarif"
    monkeypatch.setattr(
        "rulepack.engine.sarif.write_text_atomically",
        Mock(side_effect=PermissionError("denied")),
    )

    result = run_rulepack(
        "lint", "--sarif", str(report), working_directory=lint_sandbox
    )

    assert_operational_error(result, f"cannot write SARIF report '{report}'")


def test_config_reports_the_tool_and_exit_code_when_inspection_stderr_is_empty(
    *,
    lint_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 3221225781, "", "")
    monkeypatch.setattr(subprocess, "run", Mock(return_value=completed))

    result = run_rulepack("config", "--rules", working_directory=lint_sandbox)

    assert_operational_error(result, "ast-grep exited with code 3221225781")


def test_inspection_identifies_tool_when_launch_fails(
    *,
    inspection_arguments: tuple[str, ...],
    lint_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    error = OSError(206, "The filename or extension is too long")
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=error))

    result = run_rulepack(*inspection_arguments, working_directory=lint_sandbox)

    assert_operational_error(result, "ast-grep")
    assert str(error) in result.stderr


@pytest.mark.usefixtures("_fail_git_launch")
def test_lint_identifies_git_when_changed_files_cannot_be_listed(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack("lint", "--changed", "--json", working_directory=lint_sandbox)

    assert_operational_error(result, "failed to run git")


@pytest.mark.usefixtures("_fail_git_launch")
def test_packs_fetch_names_source_when_git_launch_fails() -> None:
    with pytest.raises(ConfigError, match=r"failed to run git ls-remote .* for demo"):
        fetch.run_git("ls-remote", "https://example.invalid/repo.git", source="demo")


def test_config_names_file_when_permission_is_denied(
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    error = PermissionError(13, "Permission denied", ".rulepack.toml")
    monkeypatch.setattr("rulepack.cli.commands.config.main", Mock(side_effect=error))

    assert_operational_error(run_rulepack("config", "--json"), str(error))


def test_dispatcher_propagates_key_error_when_command_has_a_bug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "rulepack.cli.commands.config.main",
        Mock(side_effect=KeyError("unexpected-bug")),
    )

    with pytest.raises(KeyError, match="unexpected-bug"):
        cli.main(["config"])


def test_hook_stays_fail_open_when_operational_error_occurs(
    *,
    hook_operational_error: Exception,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    monkeypatch.setattr(
        "rulepack.cli.commands.hook.HookRunner.scan",
        Mock(side_effect=hook_operational_error),
    )

    result = run_rulepack("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert str(hook_operational_error) in result.stderr
