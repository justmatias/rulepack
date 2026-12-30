from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand, RunScan

from .helpers import list_locations

CHANGED_LINES = ("--changed", "--changed-lines")
PRINT_WARNING = (
    "warning[sample-warning]: Sample warning check: log instead of calling print()"
)


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_reports_every_kind_of_change_when_the_branch_has_them(
    run_lint: RunScan,
) -> None:
    _, full = run_lint("--changed")

    exit_code, report = run_lint(*CHANGED_LINES)

    new_findings = [("added.py", 1), ("legacy.py", 5), ("legacy.py", 6)]
    assert list_locations(full) == sorted([*new_findings, ("legacy.py", 2)])
    assert exit_code == 1
    assert list_locations(report) == new_findings


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_prints_one_sorted_line_per_finding_when_output_is_text(
    run_rulepack: RunCommand, lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", *CHANGED_LINES, working_directory=lint_sandbox)

    assert completed.returncode == 1
    assert completed.stdout == (
        f"added.py:1:1: {PRINT_WARNING}\n"
        f"legacy.py:5:1: {PRINT_WARNING}\n"
        f"legacy.py:6:1: {PRINT_WARNING}\n"
    )


@pytest.mark.usefixtures("_change_across_the_branch", "_write_broken_rule")
def test_changed_lines_stays_failed_when_the_engine_cannot_scan(
    run_rulepack: RunCommand, lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", *CHANGED_LINES, working_directory=lint_sandbox)

    assert completed.returncode == 1
    assert "broken.yml" in completed.stderr
    assert not completed.stdout


def test_lint_fails_when_changed_lines_is_given_without_changed(
    run_rulepack: RunCommand, lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", "--changed-lines", working_directory=lint_sandbox)

    assert completed.returncode == 2
    assert "--changed-lines needs --changed" in completed.stderr
