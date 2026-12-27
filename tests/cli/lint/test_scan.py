import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from rulepack.cli import main
from tests.cli.helpers import unshare_local_rule_id
from tests.helpers import run_command, run_git

from .helpers import SAMPLE_WARNING_FIELDS


def test_lint_passes_when_repository_is_clean(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_lint()

    assert exit_code == 0, report
    assert list(report) == ["scan"]
    assert set(report["scan"]) == {"findings", "ok", "skipped"}
    assert all(step["ok"] for step in report.values())


@pytest.mark.usefixtures("_stub_failed_json_scan")
def test_json_scan_reports_diagnostic_when_engine_output_is_unusable(
    failed_json_scan_diagnostic: tuple[subprocess.CompletedProcess[str], str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, diagnostic = failed_json_scan_diagnostic
    exit_code = main(["lint", "--json"])

    report = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert report["scan"] == {"ok": False, "skipped": None, "findings": [diagnostic]}


def test_json_includes_the_range_and_note_when_the_scan_finds_a_match(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
) -> None:
    (lint_sandbox / "target.py").write_text("print(1)\n", encoding="utf-8")

    exit_code, report = run_lint("target.py")

    assert exit_code == 1
    assert report["scan"]["findings"] == [SAMPLE_WARNING_FIELDS]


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


@pytest.mark.usefixtures("_set_ascii_terminal_encoding")
def test_full_scan_prints_the_warning_when_terminal_encoding_is_ascii(
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    shutil.copy(sample_warning_file, lint_sandbox / "valid" / "greeting.py")

    completed = run_command([sys.executable, "-m", "rulepack", "lint"], lint_sandbox)

    assert completed.returncode == 1, completed.stderr
    assert "warning[sample-warning]" in completed.stdout
    assert "UnicodeEncodeError" not in completed.stderr


@pytest.mark.usefixtures("_exclude_root_file")
def test_scan_still_reports_namesake_when_root_file_is_excluded(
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


@pytest.mark.usefixtures("_write_malformed_checks_dir_sgconfig")
def test_command_fails_with_config_error_when_checks_dir_sgconfig_is_malformed(
    *,
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", working_directory=lint_sandbox)

    assert completed.returncode == 2, completed.stderr
    sgconfig = lint_sandbox / "lint" / "sgconfig.yml"
    assert f"rulepack: {sgconfig}: " in completed.stderr


@pytest.mark.usefixtures("_write_broken_rule")
def test_scan_reports_the_ast_grep_error_when_a_rule_is_broken(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_lint()

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["scan"]["findings"])


@pytest.mark.usefixtures("_append_new_violation")
def test_lint_reports_preexisting_finding_when_hooks_omit_it(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack("lint", working_directory=lint_sandbox)

    assert result.returncode == 1
    assert result.stdout.count("sample-error") == 2


@pytest.mark.usefixtures("_write_uncommitted_file", "_cause_ast_grep_error")
def test_scan_reports_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    scan: Callable[..., tuple[int, dict[str, Any]]],
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    exit_code, report = scan(shared_id_repository, "--personal-rules")

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any(ast_grep_error in line for line in report["scan"]["findings"])


@pytest.mark.usefixtures("_write_uncommitted_file", "_cause_ast_grep_error")
def test_lint_reports_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    shared = run_rulepack(
        "lint", "--personal-rules", working_directory=shared_id_repository
    )

    assert (shared.returncode, shared.stdout) == (1, "")
    assert ast_grep_error in shared.stderr
    assert "lint: scan FAILED" in shared.stderr

    unshare_local_rule_id(shared_id_repository)
    unshared = run_rulepack(
        "lint", "--personal-rules", working_directory=shared_id_repository
    )

    assert (unshared.returncode, unshared.stdout) == (
        shared.returncode,
        shared.stdout,
    )
    assert ast_grep_error in unshared.stderr
    assert "lint: scan FAILED" in unshared.stderr


@pytest.mark.usefixtures("_write_uncommitted_file", "_cause_ast_grep_error")
def test_lint_json_reports_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    shared = run_rulepack(
        "lint", "--json", "--personal-rules", working_directory=shared_id_repository
    )

    assert shared.returncode == 1
    report = json.loads(shared.stdout)
    assert not report["scan"]["ok"]
    assert any(ast_grep_error in line for line in report["scan"]["findings"])

    unshare_local_rule_id(shared_id_repository)
    unshared = run_rulepack(
        "lint", "--json", "--personal-rules", working_directory=shared_id_repository
    )

    assert (unshared.returncode, unshared.stdout) == (
        shared.returncode,
        shared.stdout,
    )
