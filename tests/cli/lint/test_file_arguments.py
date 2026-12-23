import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .helpers import write_target_files


def test_scan_reports_every_file_when_pre_commit_appends_staged_paths(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
) -> None:
    paths = write_target_files(
        lint_sandbox, "first one.py", "sub/second one.py", "-third.py"
    )

    exit_code, report = run_lint("--", *paths)

    assert exit_code == 1
    assert {
        Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]
    } == {Path(path).as_posix() for path in paths}


def test_scan_applies_an_option_when_it_follows_the_appended_paths(
    *,
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    paths = write_target_files(lint_sandbox, "a.py", "b.py")

    completed = run_rulepack("lint", *paths, "--json", working_directory=lint_sandbox)

    assert completed.returncode == 1, completed.stderr
    findings = json.loads(completed.stdout)["scan"]["findings"]
    assert {Path(finding["file"]).as_posix() for finding in findings} == {
        Path(path).as_posix() for path in paths
    }


def test_scan_rejects_paths_when_changed_is_set(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", "--changed", "a.py")

    assert completed.returncode == 2
    assert completed.stdout == ""
    assert "--changed can't be combined with file paths" in completed.stderr


def test_scan_launches_ast_grep_once_for_a_file_when_the_scan_is_targeted_json(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    launched_commands: list[list[str]],
    lint_sandbox: Path,
) -> None:
    [path] = write_target_files(lint_sandbox, "target.py")

    run_lint(path)

    assert len([command for command in launched_commands if path in command]) == 1
