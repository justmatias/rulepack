import pytest
from syrupy.assertion import SnapshotAssertion

from tests.e2e.helpers import CliProject, assert_operational_error

from .helpers import list_locations

CHANGED_LINES = ("--changed", "--changed-lines")


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_reports_every_kind_of_change_when_the_branch_has_them(
    lint_project: CliProject,
) -> None:
    full_exit_code, full = lint_project.lint("--changed")

    exit_code, report = lint_project.lint(*CHANGED_LINES)

    new_findings = [("added.py", 1), ("legacy.py", 5), ("legacy.py", 6)]
    assert full_exit_code == 1
    assert list_locations(full) == sorted([*new_findings, ("legacy.py", 2)])
    assert exit_code == 1
    assert list_locations(report) == new_findings


@pytest.mark.usefixtures("_change_across_the_branch")
def test_changed_lines_prints_one_sorted_line_per_finding_when_output_is_text(
    lint_project: CliProject, cli_snapshot: SnapshotAssertion
) -> None:
    completed = lint_project.run("lint", *CHANGED_LINES)

    assert completed.returncode == 1
    assert completed.stdout == cli_snapshot


@pytest.mark.usefixtures("_change_across_the_branch", "_write_broken_rule")
def test_changed_lines_stays_failed_when_the_engine_cannot_scan(
    lint_project: CliProject,
) -> None:
    completed = lint_project.run("lint", *CHANGED_LINES)

    assert completed.returncode == 1
    assert "broken.yml" in completed.stderr
    assert not completed.stdout


def test_lint_fails_when_changed_lines_is_given_without_changed(
    lint_project: CliProject,
) -> None:
    completed = lint_project.run("lint", "--changed-lines")

    assert_operational_error(completed, "--changed-lines needs --changed")
