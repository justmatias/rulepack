import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import typer

from rulepack.cli.commands.lint import expand_files_option, looks_like_an_option

from .helpers import write_target_files


def test_a_token_looks_like_an_option_when_a_longer_token_starts_with_a_dash() -> None:
    assert [looks_like_an_option(token) for token in ("--json", "-v", "--")] == [
        True,
        True,
        True,
    ]
    assert [looks_like_an_option(token) for token in ("-", "notes.md")] == [
        False,
        False,
    ]


def test_expand_files_option_repeats_files_when_typer_takes_one_path_per_flag(
    expansion_case: tuple[list[str], list[str]],
) -> None:
    argv, expanded = expansion_case

    assert expand_files_option(argv) == expanded


def test_expand_files_option_passes_none_when_typer_reads_the_command_line() -> None:
    assert expand_files_option(None) is None


def test_expand_files_option_fails_when_the_files_option_selects_no_path(
    pathless_files_arguments: list[str],
) -> None:
    with pytest.raises(typer.BadParameter, match=r"--files needs at least one FILE"):
        expand_files_option(pathless_files_arguments)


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
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
) -> None:
    paths = write_target_files(lint_sandbox, "first one.py", "second.py")
    arguments = [part for path in paths for part in ("--files", path)]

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
