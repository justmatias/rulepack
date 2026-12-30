import json
import shutil
from pathlib import Path

import pytest

from tests.e2e.helpers import (
    CliProject,
    RunCommand,
    assert_operational_error,
    parse_findings,
)

from .helpers import write_target_files


def test_scan_reports_every_file_when_pre_commit_appends_staged_paths(
    lint_project: CliProject,
) -> None:
    paths = write_target_files(
        lint_project.root, "first one.py", "sub/second one.py", "-third.py"
    )

    exit_code, report = lint_project.lint("--", *paths)

    assert exit_code == 1
    assert {
        Path(finding.file).as_posix() for finding in parse_findings(report["scan"])
    } == {Path(path).as_posix() for path in paths}


def test_scan_applies_an_option_when_it_follows_the_appended_paths(
    lint_project: CliProject,
) -> None:
    paths = write_target_files(lint_project.root, "a.py", "b.py")

    exit_code, payload = lint_project.run_json("lint", *paths, "--json")

    assert exit_code == 1
    assert {
        Path(finding.file).as_posix() for finding in parse_findings(payload["scan"])
    } == {Path(path).as_posix() for path in paths}


def test_scan_rejects_paths_when_changed_is_set(run_rulepack: RunCommand) -> None:
    completed = run_rulepack("lint", "--changed", "a.py")

    assert_operational_error(completed, "--changed can't be combined with file paths")


def test_files_skips_scan_when_extension_is_not_scanned(
    lint_project: CliProject,
) -> None:
    lint_project.write_text("notes.md", "# Notes\n")

    exit_code, report = lint_project.lint("notes.md")

    assert exit_code == 0
    assert report["scan"]["skipped"] == "no files to scan"


def test_files_skips_the_text_scan_when_no_rule_applies_to_them(
    lint_project: CliProject,
) -> None:
    lint_project.write_text("notes.md", "# Notes\n")

    completed = lint_project.run("lint", "notes.md")

    assert completed.returncode == 0
    assert "scan skipped (no files to scan)" in completed.stderr
    assert completed.stdout == ""


def test_files_skips_scan_when_file_is_in_an_excluded_directory(
    *,
    lint_project: CliProject,
    sample_error_file: Path,
    sample_repository: Path,
) -> None:
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    exit_code, report = lint_project.lint(relative)

    assert exit_code == 0
    assert report["scan"]["skipped"] == "no files to scan"


def test_files_scans_a_file_when_it_is_outside_the_repo(
    *, lint_project: CliProject, tmp_path: Path, sample_error_file: Path
) -> None:
    shutil.copy(sample_error_file, tmp_path / "outside.py")

    exit_code, report = lint_project.lint("../outside.py")

    assert exit_code == 1
    assert [finding.rule for finding in parse_findings(report["scan"])] == [
        "sample-error"
    ]


@pytest.mark.usefixtures("_write_exclusion_repository")
def test_explicit_scan_hides_the_same_files_as_a_full_scan_when_a_pattern_excludes(
    *,
    git_project: CliProject,
    exclusion_files: list[str],
    exclusion_case: tuple[str, set[str]],
) -> None:
    pattern, hidden = exclusion_case
    git_project.write_text(
        ".rulepack.toml", f"scan.exclude = [{json.dumps(pattern)}]\n"
    )

    reported = []
    for arguments in ((), tuple(exclusion_files)):
        exit_code, payload = git_project.lint(*arguments)
        assert exit_code == 1, arguments
        reported.append({
            Path(finding.file).as_posix() for finding in parse_findings(payload["scan"])
        })

    assert reported == [set(exclusion_files) - hidden] * 2
