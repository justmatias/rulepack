import pytest
from pydantic import TypeAdapter

from rulepack.adapters.cli import StepReport
from tests.e2e.helpers import CliProject, parse_findings


@pytest.mark.usefixtures("_write_violating_target", "_write_personal_rule")
@pytest.mark.parametrize(
    ("extra_arguments", "expected_rules"),
    [
        pytest.param([], {"sample-error"}, id="personal-rules-ignored"),
        pytest.param(
            ["--personal-rules"],
            {"sample-error", "personal-error"},
            id="personal-rules-included",
        ),
    ],
)
def test_lint_scans_personal_rules_only_when_the_flag_is_passed(
    *,
    lint_project: CliProject,
    extra_arguments: list[str],
    expected_rules: set[str],
) -> None:
    result = lint_project.run("lint", *extra_arguments, "--json", "target.py")

    assert result.returncode == 1
    report = TypeAdapter(dict[str, StepReport]).validate_json(result.stdout)
    assert {
        finding.rule for finding in parse_findings(report["scan"])
    } == expected_rules


@pytest.mark.usefixtures("_turn_off_pack_check", "_write_rival_personal_rule")
def test_lint_reports_the_personal_rule_when_the_pack_check_with_its_id_is_off(
    path_project: CliProject, bare_except_source: str
) -> None:
    path_project.write_text("target.py", bare_except_source)

    result = path_project.run("lint", "--personal-rules", "--json", "target.py")

    assert result.returncode == 1, result.stderr
    report = TypeAdapter(dict[str, StepReport]).validate_json(result.stdout)
    assert [
        (finding.rule, finding.message) for finding in parse_findings(report["scan"])
    ] == [("sample-error", "Personal rule finding")]
