import json
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.lint.command import STEPS, ScanFinding, find_tool
from tests.rulepack.helpers import run_git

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
    assert list(report) == list(STEPS)
    assert all(step["ok"] for step in report.values())


def test_json_reports_ok_skipped_and_findings_when_lint_runs(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint()

    assert {tuple(sorted(step)) for step in report.values()} == {
        ("findings", "ok", "skipped")
    }


def test_json_keeps_the_original_finding_fields_when_the_scan_finds_a_match(
    scan_print_target: Callable[[str], ScanFinding],
) -> None:
    finding = scan_print_target("--json")

    assert finding.model_dump(exclude_unset=True) == SAMPLE_WARNING_FIELDS


def test_json_details_adds_the_range_and_note_when_the_scan_finds_a_match(
    scan_print_target: Callable[[str], ScanFinding],
) -> None:
    finding = scan_print_target("--json-details")

    assert finding.model_dump(exclude_unset=True) == SAMPLE_WARNING_FIELDS | {
        "column": 1,
        "end_line": 1,
        "end_column": 9,
        "note": None,
    }


def test_scan_fails_when_file_is_invalid(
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
    assert all(report[step]["ok"] for step in STEPS if step != "scan")


def test_scan_fails_when_file_has_a_warning(
    scan_arguments: tuple[str, ...],
    run_lint: Callable[..., tuple[int, dict]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")
    hidden_directory = lint_sandbox / ".github"
    hidden_directory.mkdir()
    shutil.copy(sample_warning_file, hidden_directory / "greeting.py")

    exit_code, report = run_lint("--only", "scan", *scan_arguments)

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-warning"
    ]


def test_full_scan_passes_when_the_only_matching_rule_is_off(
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

    exit_code, report = run_lint("--only", "scan")

    assert (exit_code, report["scan"]["findings"]) == (0, [])


def test_full_scan_prints_the_warning_when_terminal_encoding_is_ascii(
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")
    shutil.copy(sample_warning_file, lint_sandbox / "valid" / "greeting.py")

    completed = run_rulepack("lint", "--only", "scan", working_directory=lint_sandbox)

    assert completed.returncode == 1, completed.stderr
    assert "warning[sample-warning]" in completed.stdout
    assert "UnicodeEncodeError" not in completed.stderr


def test_changed_skips_scan_when_nothing_changed(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--only", "scan", "--changed", "--base-ref", "main")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_files_skips_scan_when_extension_is_not_scanned(
    run_lint: Callable[..., tuple[int, dict]], lint_sandbox: Path
) -> None:
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    _, report = run_lint("--only", "scan", "--files", "notes.md")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_scan_reports_javascript_when_extensions_are_unset(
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

    exit_code, report = run_lint("--only", "scan", *scan_mode_arguments)

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {"sample-js"}


def test_files_scan_fails_when_file_has_a_warning(
    run_lint: Callable[..., tuple[int, dict]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    shutil.copy(sample_warning_file, lint_sandbox / "models.py")

    exit_code, report = run_lint("--only", "scan", "--files", "models.py")

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-warning"
    }


def test_lint_runs_given_steps_when_only_is_set(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--only", "scan")

    assert list(report) == ["scan"]


def test_lint_leaves_out_given_steps_when_skip_is_set(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--skip", "test")

    assert list(report) == ["scan", "fixtures", "packs"]


def test_files_skips_scan_when_file_is_an_invalid_fixture(
    run_lint: Callable[..., tuple[int, dict]],
    sample_error_file: Path,
    sample_repository: Path,
) -> None:
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    _, report = run_lint("--only", "scan", "--files", relative)

    assert report["scan"]["skipped"] == "no changed files to scan"


@pytest.mark.usefixtures("_clean_invalid_fixtures")
def test_fixtures_fails_when_no_check_fires_on_invalid_fixtures(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "no check fired on the invalid fixtures: invalid"
    ]


def test_fixtures_reports_unmatched_entries_when_another_entry_matches(
    lint_sandbox: Path, run_lint: Callable[..., tuple[int, dict]]
) -> None:
    clean_directory = lint_sandbox / "clean"
    clean_directory.mkdir()
    (clean_directory / "sample_error.py").write_text("x = 1\n", encoding="utf-8")
    (lint_sandbox / "clean.py").write_text("x = 1\n", encoding="utf-8")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            'invalid = ["invalid"]',
            'invalid = ["invalid", "invalid/sample_warning.py", "clean", "clean.py"]',
        ),
        encoding="utf-8",
    )

    exit_code, report = run_lint("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "no check fired on the invalid fixtures: clean, clean.py"
    ]


@pytest.mark.usefixtures("_declare_missing_fixture")
def test_fixtures_fails_when_invalid_path_is_missing(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "[fixtures].invalid paths not found: missing"
    ]


def test_fixtures_is_skipped_when_no_invalid_paths_are_declared(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack(
        "lint", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["fixtures"]["skipped"] == "no [fixtures].invalid paths"


@pytest.mark.usefixtures("_declare_root_fixture")
def test_scan_still_reports_namesake_when_root_file_is_a_fixture(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--only", "scan")

    files = {Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]}
    assert "invalid/sample_error.py" in files
    assert "sample_error.py" not in files


def test_fixtures_fails_when_repo_has_no_checks(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_config: Callable[..., Path],
) -> None:
    (git_repository / "invalid").mkdir()
    write_config('[fixtures]\ninvalid = ["invalid"]\n')

    completed = run_rulepack(
        "lint", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 1
    [finding] = json.loads(completed.stdout)["fixtures"]["findings"]
    assert finding.startswith("no check can fire on the invalid fixtures")


def test_lint_fails_when_base_ref_is_given_without_changed(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack(
        "lint", "--base-ref", "main", working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "need --changed" in completed.stderr


def test_find_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(find_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


def test_ast_grep_steps_are_skipped_when_repo_has_no_local_checks(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack(
        "lint", "--json", "--only", "test", "scan", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    skipped = {step["skipped"] for step in json.loads(completed.stdout).values()}
    assert skipped == {"no local checks in lint/"}


def test_lint_fails_when_configured_checks_dir_is_missing(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_config: Callable[..., Path],
) -> None:
    write_config('checks_dir = "checks"\n')

    completed = run_rulepack("lint", "--only", "scan", working_directory=git_repository)

    assert completed.returncode == 2
    assert "no checks at" in completed.stderr


@pytest.mark.usefixtures("_move_checks_to_custom_folder")
def test_lint_runs_checks_and_rule_tests_when_checks_dir_is_custom(
    run_lint: Callable[..., tuple[int, dict]],
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_lint("--only", "test", "scan")

    assert exit_code == 1
    assert (report["test"]["ok"], report["test"]["skipped"]) == (True, None)
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }


@pytest.mark.usefixtures("_write_sgconfig_without_tests_to_checks_dir")
def test_lint_uses_checks_dir_sgconfig_when_it_exists(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    _, report = run_lint("--only", "test")

    assert report["test"]["skipped"] == "the sgconfig has no rule tests"


@pytest.mark.usefixtures("_nest_failing_rule_test")
def test_rule_tests_fail_when_a_failing_test_is_in_a_subfolder(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint("--only", "test")

    assert exit_code == 1
    assert not report["test"]["ok"]
    assert any("sample-error" in line for line in report["test"]["findings"])


@pytest.mark.usefixtures("_remove_rule_tests_leaving_a_subfolder")
def test_rule_tests_skip_when_the_test_tree_has_no_yaml(
    run_lint: Callable[..., tuple[int, dict]],
) -> None:
    exit_code, report = run_lint("--only", "test")

    assert (exit_code, report["test"]["skipped"]) == (
        0,
        "the sgconfig has no rule tests",
    )


@pytest.mark.usefixtures("_patch_tool_directories")
def test_find_tool_returns_the_tool_on_path_when_none_is_bundled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_path = tmp_path / "bin"
    on_path.mkdir()
    tool = on_path / "ast-grep.exe"
    tool.touch(mode=0o755)
    monkeypatch.setenv("PATH", str(on_path))

    assert Path(find_tool("ast-grep.exe")) == tool


@pytest.mark.usefixtures("_write_broken_rule")
def test_step_reports_the_ast_grep_error_when_a_rule_is_broken(
    run_lint: Callable[..., tuple[int, dict]], scanning_step: str
) -> None:
    exit_code, report = run_lint("--only", scanning_step)

    assert (exit_code, report[scanning_step]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report[scanning_step]["findings"])


def test_files_scans_a_file_when_it_is_outside_the_repo(
    run_lint: Callable[..., tuple[int, dict]], tmp_path: Path, sample_error_file: Path
) -> None:
    shutil.copy(sample_error_file, tmp_path / "outside.py")

    exit_code, report = run_lint("--only", "scan", "--files", "../outside.py")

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
