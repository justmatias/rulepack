import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import run_git

from .helpers import list_locations

CHANGED_LINES = ("--changed", "--changed-lines")
PRINT_WARNING = (
    "warning[sample-warning]: Sample warning check: log instead of calling print()"
)


def test_changed_lines_reports_only_findings_on_changed_lines_when_a_file_is_edited(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    legacy_file: Path,
    legacy_edit: tuple[str, list[int]],
) -> None:
    content, lines = legacy_edit
    legacy_file.write_text(content, encoding="utf-8")
    full_exit_code, full = run_lint("--changed")

    exit_code, report = run_lint(*CHANGED_LINES)

    assert full_exit_code == 1, full
    assert list_locations(full)
    assert list_locations(report) == [("legacy.py", line) for line in lines]
    assert exit_code == int(bool(lines))


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_reports_every_kind_of_change_when_the_branch_has_them(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, full = run_lint("--changed")

    exit_code, report = run_lint(*CHANGED_LINES)

    new_findings = [("added.py", 1), ("legacy.py", 5), ("legacy.py", 6)]
    assert list_locations(full) == sorted([*new_findings, ("legacy.py", 2)])
    assert exit_code == 1
    assert list_locations(report) == new_findings


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_prints_one_sorted_line_per_finding_when_output_is_text(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", *CHANGED_LINES, working_directory=lint_sandbox)

    assert completed.returncode == 1
    assert completed.stdout == (
        f"added.py:1:1: {PRINT_WARNING}\n"
        f"legacy.py:5:1: {PRINT_WARNING}\n"
        f"legacy.py:6:1: {PRINT_WARNING}\n"
    )


def test_changed_lines_reports_the_whole_file_when_it_was_renamed(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    legacy_file: Path,
) -> None:
    before_exit_code, before = run_lint(*CHANGED_LINES)
    run_git(lint_sandbox, "mv", legacy_file.name, "moved.py")

    exit_code, report = run_lint(*CHANGED_LINES)

    assert before_exit_code == 0, before
    assert exit_code == 1
    assert list_locations(report) == [("moved.py", 2)]


def test_changed_lines_keeps_every_finding_when_there_is_no_commit(
    run_lint: Callable[..., tuple[int, dict[str, Any]]], unborn_file: Path
) -> None:
    _, before = run_lint(*CHANGED_LINES)
    unborn_file.write_text("x = 1\nprint(1)\n", encoding="utf-8")

    exit_code, report = run_lint(*CHANGED_LINES)

    assert ("target.py", 2) not in list_locations(before)
    assert exit_code == 1
    assert ("target.py", 2) in list_locations(report)


@pytest.mark.usefixtures("_change_across_the_branch", "_fail_line_diff")
def test_changed_lines_fails_when_git_cannot_read_the_changed_lines(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", *CHANGED_LINES, working_directory=lint_sandbox)

    assert completed.returncode == 2
    assert "fatal: broken" in completed.stderr
    assert not completed.stdout


@pytest.mark.usefixtures("_change_across_the_branch", "_interrupt_ast_grep")
def test_changed_lines_stays_failed_when_the_engine_cannot_scan(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", *CHANGED_LINES, working_directory=lint_sandbox)

    assert completed.returncode == 1
    assert "scan interrupted" in completed.stderr
    assert not completed.stdout


def test_lint_fails_when_changed_lines_is_given_without_changed(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", "--changed-lines", working_directory=lint_sandbox)

    assert completed.returncode == 2
    assert "--changed-lines needs --changed" in completed.stderr
