import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from rulepack.lint import StepResult
from tests import init_git_repository, point_origin_head_at, run_git

from .helpers import SAMPLE_WARNING_FIELDS, read_sarif_results


def test_changed_skips_scan_when_nothing_changed(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_lint("--changed", "--base-ref", "main")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_changed_reports_a_warning_when_a_regular_file_replaces_a_symlink(
    lint_sandbox: Path,
    scan_type_change: Callable[[], tuple[int, dict[str, Any]]],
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
    scan_type_change: Callable[[], tuple[int, dict[str, Any]]],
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
    run_lint: Callable[..., tuple[int, dict[str, Any]]], lint_sandbox: Path
) -> None:
    (lint_sandbox / "notes.md").write_text("# Notes\n", encoding="utf-8")

    _, report = run_lint("--files", "notes.md")

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_scan_reports_javascript_when_extensions_are_unset(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    scan_mode_arguments: tuple[str, ...],
) -> None:
    (lint_sandbox / ".rulepack.toml").write_text(
        '[scan]\nexclude = ["/invalid/**"]\n', encoding="utf-8"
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
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_warning_file: Path,
) -> None:
    shutil.copy(sample_warning_file, lint_sandbox / "models.py")

    exit_code, report = run_lint("--files", "models.py")

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-warning"
    }


def test_files_skips_scan_when_file_is_in_an_excluded_directory(
    *,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    sample_error_file: Path,
    sample_repository: Path,
) -> None:
    relative = sample_error_file.relative_to(sample_repository).as_posix()

    _, report = run_lint("--files", relative)

    assert report["scan"]["skipped"] == "no changed files to scan"


def test_lint_fails_when_base_ref_is_given_without_changed(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack(
        "lint", "--base-ref", "main", working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "need --changed" in completed.stderr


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
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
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


@pytest.mark.usefixtures("_stage_scan_files")
def test_scan_reports_the_same_paths_when_only_the_mode_changes(
    *,
    scan_mode_argument_sets: list[tuple[str, ...]],
    scan_finding_paths: set[str],
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    for arguments in scan_mode_argument_sets:
        exit_code, report = run_lint(*arguments)
        assert exit_code == 1
        scan = StepResult.model_validate(report["scan"])
        assert {
            Path(finding.file or "").as_posix() for finding in scan.findings
        } == scan_finding_paths, arguments


@pytest.mark.usefixtures("_stage_two_warning_files", "_spy_on_subprocess_run")
def test_staged_scan_requests_blobs_once_when_several_files_are_staged(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    subprocess_run_spy: Mock,
) -> None:
    exit_code, report = run_lint("--changed", "--staged")

    assert exit_code == 1, report
    assert sorted(
        Path(finding["file"]).as_posix() for finding in report["scan"]["findings"]
    ) == ["valid/first.py", "valid/second.py"]
    commands = [call.args[0] for call in subprocess_run_spy.call_args_list]
    assert [command for command in commands if "cat-file" in command] == [
        ["git", "cat-file", "--batch"]
    ]


@pytest.mark.usefixtures("_write_stale_sarif_report")
def test_lint_rejects_staged_before_touching_the_report_when_base_ref_is_given(
    *,
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
    staged_and_base_ref_arguments: tuple[str, ...],
) -> None:
    assert [result["ruleId"] for result in read_sarif_results(sarif_path)] == ["stale"]

    completed = run_sarif_lint(*staged_and_base_ref_arguments)

    assert completed.returncode == 2
    assert "--staged can't be combined with --base-ref" in completed.stderr
    assert [result["ruleId"] for result in read_sarif_results(sarif_path)] == ["stale"]


@pytest.mark.usefixtures("_stage_warning_then_clean_working_copy")
def test_staged_scan_reports_index_findings_when_the_working_copy_is_clean(
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_lint("--changed", "--staged")

    assert exit_code == 1, report
    assert [finding["file"] for finding in report["scan"]["findings"]] == [
        str(Path("valid/staged.py"))
    ]


@pytest.mark.usefixtures("_commit_warning_on_origin_develop")
def test_changed_compares_against_the_remote_default_branch_when_origin_head_is_set(
    run_lint: Callable[..., tuple[int, dict[str, Any]]], lint_sandbox: Path
) -> None:
    before_exit_code, before = run_lint("--changed")
    point_origin_head_at(lint_sandbox, "develop")

    exit_code, report = run_lint("--changed")

    assert before_exit_code == 1, before
    assert [finding["file"] for finding in before["scan"]["findings"]] == ["target.py"]
    assert exit_code == 0, report
    assert report["scan"]["skipped"] == "no changed files to scan"


def test_lint_fails_when_an_empty_base_ref_is_given_without_changed(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack("lint", "--base-ref", "", working_directory=lint_sandbox)

    assert completed.returncode == 2
    assert "need --changed" in completed.stderr
