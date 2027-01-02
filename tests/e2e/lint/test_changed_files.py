import shutil
from pathlib import Path

import pytest

from rulepack.adapters.cli import StepReport
from tests.e2e.helpers import (
    CliProject,
    RunCommand,
    assert_operational_error,
    parse_findings,
)
from tests.helpers.integration import init_git_repository, run_git

SCAN_PATHS = (
    "adjacent.py",
    "./-bad.py",
    "bad1.py",
    "bad[1].py",
    "cases{a,b}/bad.py",
    "sub/cases{a,b}/bad.py",
    "generated.py",
    "root.py",
    "src/bad.py",
    "src/sub/bad.py",
    "sub/cache/bad.py",
    "sub/generated.py",
    "sub/root.py",
    "sub/vendor/bad.py",
)

EXPECTED_SCAN_FINDINGS = {
    "src/sub/bad.py",
    "sub/root.py",
    "adjacent.py",
    "bad1.py",
    "sub/cases{a,b}/bad.py",
}


def test_changed_skips_scan_when_nothing_changed(lint_project: CliProject) -> None:
    exit_code, report = lint_project.lint("--changed", "--base-ref", "main")

    assert exit_code == 0
    assert report["scan"]["skipped"] == "no files to scan"


def test_scan_reports_javascript_when_a_javascript_rule_is_loaded(
    lint_project: CliProject, scan_mode_arguments: tuple[str, ...]
) -> None:
    lint_project.write_text(".rulepack.toml", '[scan]\nexclude = ["/invalid/**"]\n')
    lint_project.write_rule(
        "id: sample-js\nlanguage: JavaScript\nseverity: error\nmessage: Sample check\n"
        'rule:\n  pattern: "debugger;"\n',
        name="sample-js.yml",
    )
    lint_project.write_text("example.js", "debugger;\n")
    (lint_project.root / "--help").touch()

    exit_code, report = lint_project.lint(*scan_mode_arguments)

    assert exit_code == 1
    assert {finding.rule for finding in parse_findings(report["scan"])} == {"sample-js"}


@pytest.mark.parametrize("unused_base_ref", ["main", ""])
def test_lint_fails_when_base_ref_is_given_without_changed(
    lint_project: CliProject, unused_base_ref: str
) -> None:
    completed = lint_project.run("lint", "--base-ref", unused_base_ref)

    assert_operational_error(completed, "--base-ref needs --changed")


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
    project = CliProject(
        root=shutil.copytree(sample_repository, tmp_path / "a"),
        run_rulepack=run_rulepack,
    )
    sibling = tmp_path / "b"
    shutil.copytree(
        sample_repository, sibling, ignore=shutil.ignore_patterns("sample-error.yml")
    )
    init_git_repository(tmp_path)
    shutil.copy(sample_error_file, sibling / "other.py")
    if change_local:
        shutil.copy(sample_error_file, project.root / "local.py")
    run_git(tmp_path, "add", "a", "b")

    exit_code, payload = project.lint(*arguments)

    scan = StepReport.model_validate(payload["scan"])
    assert exit_code == (1 if expected else 0)
    assert [finding.file for finding in parse_findings(scan)] == expected
    if not expected:
        assert scan.skipped == "no files to scan"


def test_scan_reports_the_same_paths_when_only_the_mode_changes(
    lint_project: CliProject,
) -> None:
    lint_project.write_text(
        ".rulepack.toml",
        r"""scan.exclude = [
    "src/*.py", "**/generated.py", "/root.py", "vendor", "cache/",
    "/invalid/**", "/-bad.py", "/bad[[]1[]].py", '/cases\{a,b\}/',
]
""",
    )
    for name in SCAN_PATHS:
        lint_project.write_text(name, "print(1)\n")
    run_git(lint_project.root, "add", "--", *SCAN_PATHS)

    for arguments in ((), SCAN_PATHS, ("--changed", "--base-ref", "HEAD")):
        exit_code, report = lint_project.lint(*arguments)
        assert exit_code == 1
        assert {
            Path(finding.file).as_posix() for finding in parse_findings(report["scan"])
        } == EXPECTED_SCAN_FINDINGS, arguments


def test_lint_changed_reports_earlier_branch_commit_when_hooks_omit_it(
    lint_project: CliProject,
) -> None:
    run_git(lint_project.root, "checkout", "-b", "feature/earlier-work")
    lint_project.write_text("earlier.py", "print('old')\n")
    lint_project.commit("earlier branch commit")
    lint_project.write_text("current.py", "print('new')\n")

    result = lint_project.run("lint", "--changed")

    assert result.returncode == 1
    assert "earlier.py" in result.stdout
    assert "current.py" in result.stdout


def test_lint_changed_fails_when_the_repository_has_no_default_branch(
    lint_project: CliProject,
) -> None:
    run_git(lint_project.root, "branch", "--move", "trunk")

    result = lint_project.run("lint", "--changed")

    assert_operational_error(result, "pass --base-ref")


def test_lint_changed_fails_when_a_pack_is_unlocked_and_the_tree_is_clean(
    consumer_project: CliProject,
) -> None:
    assert run_git(consumer_project.root, "status", "--porcelain") == ""

    result = consumer_project.run("lint", "--changed")

    assert_operational_error(result, "source 'team' is not in the lock")
