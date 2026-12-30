from pathlib import Path

import pytest

from tests.e2e.helpers import CliProject, assert_operational_error, parse_findings


def test_lint_fails_when_a_git_pack_check_finds_a_violation(
    locked_project: CliProject,
) -> None:
    exit_code, report = locked_project.lint()

    assert exit_code == 1
    assert [finding.rule for finding in parse_findings(report["scan"])] == [
        "sample-error"
    ]


def test_lint_scans_with_a_path_source_when_the_folder_is_not_a_git_repo(
    path_project: CliProject,
) -> None:
    exit_code, report = path_project.lint()

    assert exit_code == 1
    assert parse_findings(report["scan"])[0].rule == "sample-error"
    assert not (path_project.root / "rulepack.lock").exists()


def test_lint_scans_changed_files_with_pack_checks_when_asked_for_changes(
    locked_project: CliProject,
) -> None:
    locked_project.write_text("added.py", locked_project.read_text("target.py"))

    exit_code, report = locked_project.lint("--changed", "--base-ref", "HEAD")

    assert exit_code == 1
    assert {finding.file for finding in parse_findings(report["scan"])} == {"added.py"}


@pytest.mark.usefixtures("_remove_manifest")
def test_lint_exits_with_code_2_and_no_traceback_when_a_pack_error_occurs(
    path_project: CliProject,
) -> None:
    completed = path_project.run("lint")

    assert_operational_error(completed, "has no packs.toml")


def test_scan_modes_report_the_same_rules_when_the_config_overrides_a_pack_rule(
    locked_project: CliProject,
    rule_selection_case: tuple[str, set[tuple[str, str]]],
) -> None:
    locked_project.write_text("lint/sgconfig.yml", "ruleDirs: [rules]\n")
    locked_project.write_rule(
        "id: local-print\nlanguage: Python\nseverity: warning\nmessage: Print\n"
        "rule: {pattern: print($A)}\n",
        name="local-print.yml",
    )
    locked_project.write_text("new.py", "try:\n    print(1)\nexcept:\n    raise\n")

    def report_rules_per_mode() -> list[set[tuple[str, str]]]:
        reports: list[set[tuple[str, str]]] = []
        for arguments in ((), ("new.py",), ("--changed", "--base-ref", "HEAD")):
            exit_code, payload = locked_project.lint(*arguments)
            assert exit_code == 1, arguments
            reports.append({
                (finding.rule, finding.severity)
                for finding in parse_findings(payload["scan"])
                if Path(finding.file).name == "new.py"
            })
        return reports

    config, expected = rule_selection_case
    before = report_rules_per_mode()

    locked_project.append_text(".rulepack.toml", config)

    assert before == [{("local-print", "warning"), ("sample-error", "error")}] * 3
    assert report_rules_per_mode() == [expected] * 3
