import json
import shutil
from pathlib import Path

import pytest

from rulepack.adapters.cli import StepReport
from tests.cli.helpers import RunCommand, RunScan, parse_findings
from tests.helpers.integration import init_git_repository, run_git


def test_changed_skips_scan_when_nothing_changed(run_lint: RunScan) -> None:
    _, report = run_lint("--changed", "--base-ref", "main")

    assert report["scan"]["skipped"] == "no files to scan"


def test_scan_reports_javascript_when_a_javascript_rule_is_loaded(
    *, run_lint: RunScan, lint_sandbox: Path, scan_mode_arguments: tuple[str, ...]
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


@pytest.mark.parametrize("unused_base_ref", ["main", ""])
def test_lint_fails_when_base_ref_is_given_without_changed(
    *, run_rulepack: RunCommand, lint_sandbox: Path, unused_base_ref: str
) -> None:
    completed = run_rulepack(
        "lint", "--base-ref", unused_base_ref, working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "--base-ref needs --changed" in completed.stderr


@pytest.mark.parametrize(
    "case",
    [
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("../b/other.py",), True, [str(Path("../b/other.py"))]),
        (("--changed",), False, []),
    ],
    ids=[
        "full",
        "changed",
        "explicit-sibling",
        "changed-sibling-only",
    ],
)
def test_nested_project_scans_sibling_only_when_explicit(
    *,
    tmp_path: Path,
    sample_repository: Path,
    sample_error_file: Path,
    run_rulepack: RunCommand,
    case: tuple[tuple[str, ...], bool, list[str]],
) -> None:
    arguments, change_local, expected = case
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

    scan = StepReport.model_validate(json.loads(completed.stdout)["scan"])
    assert [finding.file for finding in parse_findings(scan)] == expected
    if not expected:
        assert scan.skipped == "no files to scan"


@pytest.mark.usefixtures("_stage_scan_files")
def test_scan_reports_the_same_paths_when_only_the_mode_changes(
    *,
    scan_mode_argument_sets: list[tuple[str, ...]],
    scan_finding_paths: set[str],
    run_lint: RunScan,
) -> None:
    for arguments in scan_mode_argument_sets:
        exit_code, report = run_lint(*arguments)
        assert exit_code == 1
        assert {
            Path(finding.file).as_posix() for finding in parse_findings(report["scan"])
        } == scan_finding_paths, arguments


@pytest.mark.usefixtures("_commit_on_earlier_branch", "_write_uncommitted_print")
def test_lint_changed_reports_earlier_branch_commit_when_hooks_omit_it(
    lint_sandbox: Path, run_rulepack: RunCommand
) -> None:
    result = run_rulepack("lint", "--changed", working_directory=lint_sandbox)

    assert result.returncode == 1
    assert "earlier.py" in result.stdout
    assert "current.py" in result.stdout


def test_lint_changed_fails_when_a_pack_is_unlocked_and_the_tree_is_clean(
    consumer: Path, run_rulepack: RunCommand
) -> None:
    assert run_git(consumer, "status", "--porcelain") == ""

    result = run_rulepack("lint", "--changed", working_directory=consumer)

    assert result.returncode == 2
    assert "source 'team' is not in the lock" in result.stderr
