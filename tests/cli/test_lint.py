import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

import pytest
from pydantic import TypeAdapter

from rulepack.cli import main
from rulepack.engine import Finding
from rulepack.lint import StepResult
from tests import init_git_repository, run_command, run_git
from tests.lint.helpers import (
    list_finding_ranges,
    list_sarif_ranges,
    list_sarif_uris,
    read_sarif_results,
)

SAMPLE_WARNING_FIELDS = {
    "file": "target.py",
    "line": 1,
    "rule": "sample-warning",
    "severity": "warning",
    "message": "Sample warning check: log instead of calling print()",
}


def test_lint_passes_when_repository_is_clean(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint()

    assert exit_code == 0, report
    assert list(report) == ["scan"]
    assert all(step["ok"] for step in report.values())


def test_json_reports_ok_skipped_and_findings_when_lint_runs(
    run_lint: Callable[..., tuple[int, dict]],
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
    run_lint: Callable[..., tuple[int, dict]],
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
    run_lint: Callable[..., tuple[int, dict]],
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
    run_lint: Callable[..., tuple[int, dict]],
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


def test_changed_skips_scan_when_nothing_changed(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--changed", "--base-ref", "main")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_changed_reports_a_warning_when_a_regular_file_replaces_a_symlink(
    lint_sandbox: Path,
    scan_type_change: Callable[[], tuple[int, dict]],
) -> None:
    run_git(lint_sandbox, "config", "core.symlinks", "true")
    target = lint_sandbox / "target.py"
    target.write_text("other.py", encoding="utf-8")
    blob = run_git(lint_sandbox, "hash-object", "-w", target.name).strip()
    run_git(
        lint_sandbox, "update-index", "--add", "--cacheinfo", f"120000,{blob},target.py"
    )
    run_git(lint_sandbox, "commit", "-qm", "track symlink")
    assert run_git(lint_sandbox, "ls-tree", "HEAD", target.name).startswith("120000")

    target.write_text("print(1)\n", encoding="utf-8")

    exit_code, report = scan_type_change()

    assert exit_code == 1, report
    assert report["scan"]["findings"] == [SAMPLE_WARNING_FIELDS]


def test_changed_skips_scan_when_a_symlink_replaces_a_regular_file(
    *,
    lint_sandbox: Path,
    commit: Callable[..., None],
    scan_type_change: Callable[[], tuple[int, dict]],
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("x = 1", encoding="utf-8")
    (lint_sandbox / "other.py").write_text("print(1)", encoding="utf-8")
    commit(lint_sandbox)
    assert target.is_file() and not target.is_symlink()

    target.unlink()
    try:
        target.symlink_to("other.py")
    except OSError as error:
        pytest.skip(f"Cannot create symlinks: {error}")

    exit_code, report = scan_type_change()

    assert exit_code == 0, report
    assert report["scan"]["skipped"] == "no changed files to scan"


def test_files_skips_scan_when_extension_is_not_scanned(
    run_lint: Callable[..., tuple[int, dict]], lint_sandbox: Path
) -> None:
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    _, report = run_lint("--files", "notes.md")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_scan_reports_javascript_when_extensions_are_unset(
    *,
    run_lint: Callable[..., tuple[int, dict]],
    lint_sandbox: Path,
    scan_mode_arguments: tuple[str, ...],
) -> None:
    (lint_sandbox / ".rulepack.toml").write_text(
        '[fixtures]\ninvalid = ["invalid"]\n', encoding="utf-8"
    )
    (lint_sandbox / "lint" / "rules" / "sample-js.yml").write_text(
        "id: sample-js\nlanguage: JavaScript\nseverity: error\nmessage: Sample check\n"
        'rule:\n  pattern: "debugger;"\n',
        encoding="utf-8",
    )
    (lint_sandbox / "example.js").write_text("debugger;\n", encoding="utf-8")
    (lint_sandbox / "--help").touch()

    exit_code, report = run_lint(*scan_mode_arguments)

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {"sample-js"}


def test_files_scan_fails_when_file_has_a_warning(
    *,
    run_lint: Callable[..., tuple[int, dict]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    shutil.copy(sample_warning_file, lint_sandbox / "models.py")

    exit_code, report = run_lint("--files", "models.py")

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-warning"
    }


def test_files_skips_scan_when_file_is_an_invalid_fixture(
    *,
    run_lint: Callable[..., tuple[int, dict]],
    sample_error_file: Path,
    sample_repository: Path,
) -> None:
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    _, report = run_lint("--files", relative)

    assert report["scan"]["skipped"] == "no changed files to scan"


@pytest.mark.usefixtures("_declare_root_fixture")
def test_scan_still_reports_namesake_when_root_file_is_a_fixture(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint()

    files = {Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]}
    assert "invalid/sample_error.py" in files
    assert "sample_error.py" not in files


def test_lint_fails_when_base_ref_is_given_without_changed(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack(
        "lint", "--base-ref", "main", working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "need --changed" in completed.stderr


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
    run_lint: Callable[..., tuple[int, dict]],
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
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint()

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["scan"]["findings"])


def test_nested_project_scans_sibling_only_when_explicit(
    *,
    tmp_path: Path,
    sample_repository: Path,
    sample_error_file: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    nested_scan_case: tuple[tuple[str, ...], bool, list[str]],
) -> None:
    arguments, change_local, expected = nested_scan_case
    project = shutil.copytree(sample_repository, tmp_path / "a")
    sibling = tmp_path / "b"
    shutil.copytree(
        sample_repository, sibling, ignore=shutil.ignore_patterns("sample-error.yml")
    )
    init_git_repository(tmp_path)
    shutil.copy(sample_error_file, sibling / "other.py")
    if change_local:
        shutil.copy(sample_error_file, project / "local.py")
    run_git(tmp_path, "add", "a", "b")

    completed = run_rulepack("lint", "--json", *arguments, working_directory=project)

    scan = StepResult.model_validate(json.loads(completed.stdout)["scan"])
    assert [finding.file for finding in scan.findings] == expected
    if not expected:
        assert scan.skipped == "no changed files to scan"


def test_files_scans_a_file_when_it_is_outside_the_repo(
    *,
    run_lint: Callable[..., tuple[int, dict]],
    tmp_path: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, tmp_path / "outside.py")

    exit_code, report = run_lint("--files", "../outside.py")

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


def test_changed_fails_when_the_folder_is_not_a_git_repository(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], tmp_path: Path
) -> None:
    completed = run_rulepack("lint", "--changed", working_directory=tmp_path)

    assert completed.returncode == 2
    assert "--changed needs a git repository" in completed.stderr


@pytest.mark.usefixtures("_write_function_rule")
def test_sarif_scan_fails_when_a_rule_fires_at_any_enabled_severity(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    assert "[function-definition]" in completed.stderr
    results = read_sarif_results(sarif_path)
    assert [result["ruleId"] for result in results] == ["function-definition"]
    assert list_sarif_uris(results) == ["valid/greeting.py"]
    assert results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 6


@pytest.mark.usefixtures("_write_function_rule")
def test_sarif_ranges_match_json_details_when_a_rule_fires_at_any_enabled_severity(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
) -> None:
    _, json_report = run_detailed_lint()

    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert len(json_ranges) == 1
    assert list_sarif_ranges(read_sarif_results(sarif_path)) == json_ranges


@pytest.mark.usefixtures("_stage_warning_then_clean_working_copy")
def test_sarif_ranges_match_json_details_when_scan_uses_staged_files(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
) -> None:
    _, json_report = run_detailed_lint("--changed", "--staged")

    completed = run_sarif_lint("--changed", "--staged")

    assert completed.returncode == 1, completed.stderr
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert len(json_ranges) == 1
    assert list_sarif_ranges(read_sarif_results(sarif_path)) == json_ranges


def test_sarif_ranges_match_json_details_when_paths_are_not_ascii(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
    non_ascii_finding_locations: list[tuple[str, str, int]],
) -> None:
    _, json_report = run_detailed_lint()

    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    results = read_sarif_results(sarif_path)
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert list_sarif_ranges(results) == json_ranges
    assert [location[:3] for location in json_ranges] == non_ascii_finding_locations
    assert sorted(list_sarif_uris(results)) == sorted(
        quote(file) for _, file, *_ in json_ranges
    )


def test_sarif_scan_passes_with_an_empty_report_when_code_is_clean(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint()

    assert completed.returncode == 0, completed.stderr
    assert read_sarif_results(sarif_path) == []


def test_sarif_report_is_empty_when_changed_selects_no_file(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint("--changed", "--base-ref", "main")

    assert completed.returncode == 0, completed.stderr
    assert "scan skipped (no changed files to scan)" in completed.stderr
    assert read_sarif_results(sarif_path) == []


@pytest.mark.usefixtures("_stage_warning_then_clean_working_copy")
def test_sarif_reports_the_staged_content_when_scan_uses_staged_files(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint("--changed", "--staged")

    assert completed.returncode == 1, completed.stderr
    assert list_sarif_uris(read_sarif_results(sarif_path)) == ["valid/staged.py"]


@pytest.mark.usefixtures("_write_broken_rule", "_write_stale_sarif_report")
def test_sarif_scan_fails_without_a_report_when_a_rule_is_broken(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    assert sarif_path.read_text(encoding="utf-8") == "stale"

    completed = run_sarif_lint()

    assert completed.returncode == 1
    assert "broken.yml" in completed.stderr
    assert not sarif_path.exists()


def test_sarif_is_rejected_when_combined_with_json_output(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], json_flag: str
) -> None:
    completed = run_sarif_lint(json_flag)

    assert completed.returncode == 2
    assert "--sarif can't be combined with --json" in completed.stderr


@pytest.mark.usefixtures("_stage_scan_files")
def test_scan_reports_the_same_paths_when_only_the_mode_changes(
    scan_paths: list[str], run_lint: Callable[..., tuple[int, dict]]
) -> None:
    expected = {
        "src/sub/bad.py",
        "sub/root.py",
        "adjacent.py",
        "bad1.py",
        "sub/cases{a,b}/bad.py",
    }
    for arguments in (
        (),
        ("--files", *scan_paths),
        ("--changed", "--base-ref", "HEAD"),
        ("--changed", "--staged"),
    ):
        exit_code, report = run_lint(*arguments)
        assert exit_code == 1
        scan = StepResult.model_validate(report["scan"])
        assert {
            Path(finding.file or "").as_posix() for finding in scan.findings
        } == expected, arguments
