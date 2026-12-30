from pathlib import Path

import pytest

from tests.e2e.helpers import CliProject, parse_findings


def test_lint_fails_when_a_git_pack_check_finds_a_violation(
    locked_project: CliProject,
) -> None:
    exit_code, report = locked_project.lint()

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


def test_lint_scans_with_a_path_source_when_the_folder_is_not_a_git_repo(
    path_project: CliProject,
) -> None:
    exit_code, report = path_project.lint()

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"
    assert not (path_project.root / "rulepack.lock").exists()


def test_lint_scans_changed_files_with_pack_checks_when_asked_for_changes(
    locked_project: CliProject,
) -> None:
    locked_project.write_text("added.py", locked_project.read_text("target.py"))

    exit_code, report = locked_project.lint("--changed", "--base-ref", "HEAD")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {"added.py"}


@pytest.mark.usefixtures("_remove_manifest")
def test_lint_exits_with_code_2_and_no_traceback_when_a_pack_error_occurs(
    path_project: CliProject,
) -> None:
    completed = path_project.run("lint")

    assert completed.returncode == 2
    assert "has no packs.toml" in completed.stderr
    assert "Traceback" not in completed.stderr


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
        return [
            {
                (finding.rule, finding.severity)
                for finding in parse_findings(
                    locked_project.lint(*arguments)[1]["scan"]
                )
                if Path(finding.file).name == "new.py"
            }
            for arguments in ((), ("new.py",), ("--changed", "--base-ref", "HEAD"))
        ]

    config, expected = rule_selection_case
    before = report_rules_per_mode()

    locked_project.append_text(".rulepack.toml", config)

    assert before == [{("local-print", "warning"), ("sample-error", "error")}] * 3
    assert report_rules_per_mode() == [expected] * 3
