import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .helpers import write_target_files


def test_scan_reports_every_file_when_pre_commit_appends_the_paths_to_one_option(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
) -> None:
    """pre-commit runs `rulepack lint --files` and appends every staged path to it."""
    paths = write_target_files(
        lint_sandbox, "first one.py", "sub/second one.py", "third.py"
    )

    exit_code, report = run_lint("--files", *paths)

    assert exit_code == 1
    assert {
        Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]
    } == {Path(path).as_posix() for path in paths}


def test_scan_reports_the_same_files_when_the_option_is_repeated(
    *,
    files_use_equals: bool,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
) -> None:
    paths = write_target_files(lint_sandbox, "first one.py", "second.py")
    arguments = (
        [f"--files={path}" for path in paths]
        if files_use_equals
        else [part for path in paths for part in ("--files", path)]
    )

    exit_code, report = run_lint(*arguments)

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

    completed = run_rulepack(
        "lint", "--files", *paths, "--json", working_directory=lint_sandbox
    )

    assert completed.returncode == 1, completed.stderr
    findings = json.loads(completed.stdout)["scan"]["findings"]
    assert {Path(finding["file"]).as_posix() for finding in findings} == {
        Path(path).as_posix() for path in paths
    }


def test_scan_fails_before_running_when_the_files_arguments_miss_a_path(
    *,
    files_usage_error: tuple[tuple[str, ...], str],
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    arguments, detail = files_usage_error

    completed = run_rulepack("lint", *arguments, working_directory=lint_sandbox)

    assert completed.returncode == 2, completed.stderr
    assert completed.stdout == ""
    assert detail in completed.stderr


def test_scan_rejects_files_as_an_extra_argument_when_after_the_options_marker(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", "--", "--files")

    assert completed.returncode == 2
    assert "unexpected extra argument(s) (--files)" in completed.stderr
    assert completed.stdout == ""
