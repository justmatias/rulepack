import json
import shutil
import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.lint.command import STEPS, find_tool
from tests.rulepack.helpers import run_git


def test_lint_passes_when_repository_is_clean(run_lint):
    exit_code, report = run_lint()

    assert exit_code == 0, report
    assert list(report) == list(STEPS)
    assert all(step["ok"] for step in report.values())


def test_json_reports_ok_skipped_and_findings_when_lint_runs(run_lint):
    _, report = run_lint()

    assert {tuple(sorted(step)) for step in report.values()} == {
        ("findings", "ok", "skipped")
    }


def test_scan_fails_when_file_is_invalid(
    run_lint, lint_sandbox: Path, sample_error_file: Path
):
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_lint()

    assert exit_code == 1
    assert not report["scan"]["ok"]
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }
    assert all(report[step]["ok"] for step in STEPS if step != "scan")


def test_changed_fails_when_file_has_a_warning_the_full_scan_tolerates(
    run_lint, lint_sandbox: Path, sample_warning_file: Path
):
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")
    shutil.copy(sample_warning_file, lint_sandbox / "valid" / "greeting.py")

    full_exit_code, full = run_lint("--only", "scan")
    changed_exit_code, changed = run_lint("--only", "scan", "--changed")

    assert (full_exit_code, full["scan"]["ok"]) == (0, True)
    assert (changed_exit_code, changed["scan"]["ok"]) == (1, False)


def test_changed_skips_scan_when_nothing_changed(run_lint):
    _, report = run_lint("--only", "scan", "--changed", "--base-ref", "main")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_files_skips_scan_when_extension_is_not_scanned(run_lint, lint_sandbox: Path):
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    _, report = run_lint("--only", "scan", "--files", "notes.md")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_files_scan_fails_when_file_has_a_warning(
    run_lint, lint_sandbox: Path, sample_warning_file: Path
):
    shutil.copy(sample_warning_file, lint_sandbox / "models.py")

    exit_code, report = run_lint("--only", "scan", "--files", "models.py")

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-warning"
    }


def test_lint_runs_given_steps_when_only_is_set(run_lint):
    _, report = run_lint("--only", "scan")

    assert list(report) == ["scan"]


def test_lint_leaves_out_given_steps_when_skip_is_set(run_lint):
    _, report = run_lint("--skip", "test")

    assert list(report) == ["scan", "fixtures", "packs"]


def test_files_skips_scan_when_file_is_an_invalid_fixture(
    run_lint, sample_error_file: Path, sample_repository: Path
):
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    _, report = run_lint("--only", "scan", "--files", relative)

    assert report["scan"]["skipped"] == "no changed files to scan"


@pytest.mark.usefixtures("_clean_invalid_fixtures")
def test_fixtures_fails_when_no_check_fires_on_invalid_fixtures(run_lint):
    exit_code, report = run_lint("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "no check fired on the invalid fixtures: invalid"
    ]


@pytest.mark.usefixtures("_declare_missing_fixture")
def test_fixtures_fails_when_invalid_path_is_missing(run_lint):
    exit_code, report = run_lint("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "[fixtures].invalid paths not found: missing"
    ]


def test_fixtures_is_skipped_when_no_invalid_paths_are_declared(
    run_rulepack, git_repository: Path
):
    completed = run_rulepack(
        "lint", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["fixtures"]["skipped"] == "no [fixtures].invalid paths"


@pytest.mark.usefixtures("_declare_root_fixture")
def test_scan_still_reports_namesake_when_root_file_is_a_fixture(run_lint):
    _, report = run_lint("--only", "scan")

    files = {Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]}
    assert "invalid/sample_error.py" in files
    assert "sample_error.py" not in files


def test_fixtures_fails_when_repo_has_no_checks(
    run_rulepack, git_repository: Path, write_config
):
    (git_repository / "invalid").mkdir()
    write_config('[fixtures]\ninvalid = ["invalid"]\n')

    completed = run_rulepack(
        "lint", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 1
    [finding] = json.loads(completed.stdout)["fixtures"]["findings"]
    assert finding.startswith("no check can fire on the invalid fixtures")


def test_lint_fails_when_base_ref_is_given_without_changed(
    run_rulepack, lint_sandbox: Path
):
    completed = run_rulepack(
        "lint", "--base-ref", "main", working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "need --changed" in completed.stderr


def test_find_tool_returns_bundled_ast_grep_when_it_is_installed():
    resolved = Path(find_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


def test_ast_grep_steps_are_skipped_when_repo_has_no_local_checks(
    run_rulepack, git_repository: Path
):
    completed = run_rulepack(
        "lint", "--json", "--only", "test", "scan", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    skipped = {step["skipped"] for step in json.loads(completed.stdout).values()}
    assert skipped == {"no local checks in lint/"}


def test_lint_fails_when_configured_sgconfig_is_missing(
    run_rulepack, git_repository: Path, write_config
):
    write_config('sgconfig = "checks/sgconfig.yml"\n')

    completed = run_rulepack(
        "lint", "--json", "--only", "scan", working_directory=git_repository
    )

    assert completed.returncode == 2
    assert "no ast-grep config at" in completed.stderr


def test_lint_fails_when_configured_checks_dir_is_missing(
    run_rulepack, git_repository: Path, write_config
):
    write_config('checks_dir = "checks"\n')

    completed = run_rulepack("lint", "--only", "scan", working_directory=git_repository)

    assert completed.returncode == 2
    assert "no checks at" in completed.stderr


@pytest.mark.usefixtures("_move_checks_to_custom_folder")
def test_lint_runs_checks_and_rule_tests_when_checks_dir_is_custom(
    run_lint, lint_sandbox: Path, sample_error_file: Path
):
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_lint("--only", "test", "scan")

    assert exit_code == 1
    assert (report["test"]["ok"], report["test"]["skipped"]) == (True, None)
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }


@pytest.mark.usefixtures("_write_sgconfig_without_tests_to_checks_dir")
def test_lint_uses_checks_dir_sgconfig_when_it_exists(run_lint):
    _, report = run_lint("--only", "test")

    assert report["test"]["skipped"] == "the sgconfig has no rule tests"
