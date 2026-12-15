import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from rulepack.cli import main
from rulepack.engine import Finding
from rulepack.lint import StepResult
from tests import run_command, run_git

from .helpers import SAMPLE_WARNING_FIELDS


def test_lint_passes_when_repository_is_clean(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_lint()

    assert exit_code == 0, report
    assert list(report) == ["scan"]
    assert all(step["ok"] for step in report.values())


def test_json_reports_ok_skipped_and_findings_when_lint_runs(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_lint()

    assert {tuple(sorted(step)) for step in report.values()} == {
        ("findings", "ok", "skipped")
    }


@pytest.mark.usefixtures("_stub_failed_json_scan")
def test_json_scan_reports_diagnostic_when_engine_output_is_unusable(
    failed_json_scan_diagnostic: tuple[subprocess.CompletedProcess[str], str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, diagnostic = failed_json_scan_diagnostic
    exit_code = main(["lint", "--json"])

    report = TypeAdapter(dict[str, StepResult]).validate_json(capsys.readouterr().out)
    assert exit_code == 1
    assert report["scan"] == StepResult(ok=False, messages=[diagnostic])


def test_json_keeps_the_original_finding_fields_when_the_scan_finds_a_match(
    scan_print_target: Callable[[str], Finding],
) -> None:
    finding = scan_print_target("--json")

    assert finding.model_dump(exclude_unset=True) == SAMPLE_WARNING_FIELDS


def test_json_details_adds_the_range_and_note_when_the_scan_finds_a_match(
    scan_print_target: Callable[[str], Finding],
) -> None:
    finding = scan_print_target("--json-details")

    assert finding.model_dump(exclude_unset=True) == SAMPLE_WARNING_FIELDS | {
        "column": 1,
        "end_line": 1,
        "end_column": 9,
        "note": None,
    }


def test_scan_fails_when_file_is_invalid(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_lint()

    assert exit_code == 1
    assert not report["scan"]["ok"]
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }


def test_scan_fails_when_file_has_a_warning(
    *,
    scan_arguments: tuple[str, ...],
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")
    hidden_directory = lint_sandbox / ".github"
    hidden_directory.mkdir()
    shutil.copy(sample_warning_file, hidden_directory / "greeting.py")

    exit_code, report = run_lint(*scan_arguments)

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-warning"
    ]


def test_full_scan_passes_when_the_only_matching_rule_is_off(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    rule = lint_sandbox / "lint" / "rules" / "sample-warning.yml"
    contents = rule.read_text(encoding="utf-8")
    rule.write_text(
        contents.replace("severity: warning", "severity: off"), encoding="utf-8"
    )
    shutil.copy(sample_warning_file, lint_sandbox / "valid" / "greeting.py")

    exit_code, report = run_lint()

    assert (exit_code, report["scan"]["findings"]) == (0, [])


def test_full_scan_prints_the_warning_when_terminal_encoding_is_ascii(
    *,
    monkeypatch: pytest.MonkeyPatch,
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")
    shutil.copy(sample_warning_file, lint_sandbox / "valid" / "greeting.py")

    completed = run_command([sys.executable, "-m", "rulepack", "lint"], lint_sandbox)

    assert completed.returncode == 1, completed.stderr
    assert "warning[sample-warning]" in completed.stdout
    assert "UnicodeEncodeError" not in completed.stderr


@pytest.mark.usefixtures("_declare_root_fixture")
def test_scan_still_reports_namesake_when_root_file_is_a_fixture(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_lint()

    files = {Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]}
    assert "invalid/sample_error.py" in files
    assert "sample_error.py" not in files


def test_scan_is_skipped_when_repo_has_no_local_checks(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack("lint", "--json", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["scan"]["skipped"] == "no local checks in lint/"


def test_lint_fails_when_configured_checks_dir_is_missing(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_config: Callable[..., Path],
) -> None:
    write_config('checks_dir = "checks"\n')

    completed = run_rulepack("lint", working_directory=git_repository)

    assert completed.returncode == 2
    assert "no checks at" in completed.stderr


@pytest.mark.usefixtures("_move_checks_to_custom_folder")
def test_lint_runs_checks_when_checks_dir_is_custom(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_lint()

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }


@pytest.mark.usefixtures("_write_malformed_checks_dir_sgconfig")
def test_command_fails_with_config_error_when_checks_dir_sgconfig_is_malformed(
    *,
    ast_grep_command: tuple[str, ...],
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(*ast_grep_command, working_directory=lint_sandbox)

    assert completed.returncode == 2, completed.stderr
    sgconfig = lint_sandbox / "lint" / "sgconfig.yml"
    assert f"rulepack {ast_grep_command[0]}: {sgconfig}: " in completed.stderr


@pytest.mark.usefixtures("_write_broken_rule")
def test_scan_reports_the_ast_grep_error_when_a_rule_is_broken(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_lint()

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["scan"]["findings"])
