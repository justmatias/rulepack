import re
import shutil
from pathlib import Path

import pytest

from tests.e2e.helpers import CliProject, assert_operational_error, parse_findings
from tests.helpers.integration import run_git, write_broken_rule

from .helpers import SAMPLE_WARNING_FIELDS


def test_lint_passes_when_repository_is_clean(lint_project: CliProject) -> None:
    exit_code, report = lint_project.lint()

    assert exit_code == 0, report
    assert list(report) == ["scan"]
    assert set(report["scan"]) == {"findings", "ok", "skipped"}
    assert all(step["ok"] for step in report.values())


def test_json_includes_the_range_and_note_when_the_scan_finds_a_match(
    lint_project: CliProject,
) -> None:
    lint_project.write_text("target.py", "print(1)\n")

    exit_code, report = lint_project.lint("target.py")

    assert exit_code == 1
    assert report["scan"]["findings"] == [SAMPLE_WARNING_FIELDS]


def test_scan_fails_when_file_is_invalid(
    lint_project: CliProject, sample_error_file: Path
) -> None:
    shutil.copy(sample_error_file, lint_project.root / "valid" / "zz_scan_target.py")

    exit_code, report = lint_project.lint()

    assert exit_code == 1
    assert not report["scan"]["ok"]
    assert {finding.rule for finding in parse_findings(report["scan"])} == {
        "sample-error"
    }


@pytest.mark.parametrize(
    "scan_arguments", [(), ("--changed",)], ids=["full", "changed"]
)
def test_scan_fails_when_file_has_a_warning(
    *,
    scan_arguments: tuple[str, ...],
    lint_project: CliProject,
    sample_warning_file: Path,
) -> None:
    run_git(lint_project.root, "checkout", "--quiet", "-b", "feature")
    hidden_directory = lint_project.root / ".github"
    hidden_directory.mkdir()
    shutil.copy(sample_warning_file, hidden_directory / "greeting.py")

    exit_code, report = lint_project.lint(*scan_arguments)

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert [finding.rule for finding in parse_findings(report["scan"])] == [
        "sample-warning"
    ]


def test_full_scan_passes_when_the_only_matching_rule_is_off(
    lint_project: CliProject, sample_warning_file: Path
) -> None:
    lint_project.replace_text(
        relative="lint/rules/sample-warning.yml",
        old="severity: warning",
        new="severity: off",
    )
    shutil.copy(sample_warning_file, lint_project.root / "valid" / "greeting.py")

    exit_code, report = lint_project.lint()

    assert exit_code == 0
    assert parse_findings(report["scan"]) == []


def test_full_scan_prints_the_warning_when_terminal_encoding_is_ascii(
    lint_project: CliProject, sample_warning_file: Path
) -> None:
    shutil.copy(sample_warning_file, lint_project.root / "valid" / "greeting.py")

    completed = lint_project.run("lint", stdout_encoding="ascii")

    assert completed.returncode == 1, completed.stderr
    assert "warning[sample-warning]" in completed.stdout
    assert "UnicodeEncodeError" not in completed.stderr


def test_scan_still_reports_namesake_when_root_file_is_excluded(
    lint_project: CliProject, sample_error_file: Path
) -> None:
    shutil.copy(sample_error_file, lint_project.root / sample_error_file.name)
    lint_project.write_text(
        ".rulepack.toml", f'scan.exclude = ["/{sample_error_file.name}"]\n'
    )

    exit_code, report = lint_project.lint()

    assert exit_code == 1
    files = {
        Path(finding.file).as_posix() for finding in parse_findings(report["scan"])
    }
    assert "invalid/sample_error.py" in files
    assert "sample_error.py" not in files


def test_scan_is_skipped_when_repo_has_no_local_checks(
    git_project: CliProject,
) -> None:
    exit_code, report = git_project.lint()

    assert exit_code == 0
    assert report["scan"]["skipped"] == "no local checks in lint/"


def test_command_fails_with_config_error_when_checks_dir_sgconfig_is_malformed(
    lint_project: CliProject,
) -> None:
    lint_project.write_text("lint/sgconfig.yml", "ruleDirs: rules\n")

    completed = lint_project.run("lint")

    sgconfig = lint_project.root / "lint" / "sgconfig.yml"
    assert_operational_error(completed, f"rulepack: {sgconfig}: ")


@pytest.mark.usefixtures("_write_broken_rule")
def test_scan_reports_the_ast_grep_error_when_a_rule_is_broken(
    lint_project: CliProject,
) -> None:
    exit_code, report = lint_project.lint()

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["scan"]["findings"])


@pytest.mark.usefixtures("_append_new_violation")
def test_lint_reports_preexisting_finding_when_hooks_omit_it(
    lint_project: CliProject,
) -> None:
    result = lint_project.run("lint")

    assert result.returncode == 1
    locations = re.findall(r"target\.py:\d+:\d+", result.stdout)
    assert locations == ["target.py:3:1", "target.py:8:1"]


def test_scan_reports_the_ast_grep_error_when_a_local_rule_shares_its_id(
    shared_id_project: CliProject,
) -> None:
    write_broken_rule(shared_id_project.root)

    exit_code, report = shared_id_project.lint("--personal-rules")

    assert (exit_code, report["scan"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["scan"]["findings"])


@pytest.mark.usefixtures("_hide_ast_grep")
def test_lint_exits_two_when_ast_grep_is_missing_and_a_local_rule_shares_its_id(
    shared_id_project: CliProject,
) -> None:
    completed = shared_id_project.run("lint", "--json", "--personal-rules")

    assert_operational_error(completed, "'ast-grep' was not found")
