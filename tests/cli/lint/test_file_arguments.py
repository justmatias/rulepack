import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from rulepack.lint import StepResult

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


def test_files_skips_scan_when_extension_is_not_scanned(
    run_lint: Callable[..., tuple[int, dict[str, Any]]], lint_sandbox: Path
) -> None:
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    _, report = run_lint("notes.md")

    assert report["scan"]["skipped"] == "no files to scan"


def test_files_skips_the_text_scan_when_no_rule_applies_to_them(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    completed = run_rulepack("lint", "notes.md", working_directory=lint_sandbox)

    assert completed.returncode == 0
    assert "scan skipped (no files to scan)" in completed.stderr
    assert completed.stdout == ""


def test_files_skips_scan_when_file_is_in_an_excluded_directory(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    sample_error_file: Path,
    sample_repository: Path,
) -> None:
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    _, report = run_lint(relative)

    assert report["scan"]["skipped"] == "no files to scan"


def test_files_scans_a_file_when_it_is_outside_the_repo(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    tmp_path: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, tmp_path / "outside.py")

    exit_code, report = run_lint("../outside.py")

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


@pytest.mark.usefixtures("_write_exclusion_repository")
def test_explicit_scan_hides_the_same_files_as_a_full_scan_when_a_pattern_excludes(
    *,
    git_repository: Path,
    write_config: Callable[..., Path],
    scan: Callable[..., tuple[int, dict[str, Any]]],
    exclusion_files: list[str],
    exclusion_case: tuple[str, set[str]],
) -> None:
    pattern, hidden = exclusion_case
    write_config(f"scan.exclude = [{json.dumps(pattern)}]\n")

    reported = [
        {
            Path(finding.file or "").as_posix()
            for finding in StepResult.model_validate(
                scan(git_repository, *arguments)[1]["scan"]
            ).findings
        }
        for arguments in ((), tuple(exclusion_files))
    ]

    assert reported == [set(exclusion_files) - hidden] * 2
