import json

import pytest

from tests.e2e.helpers import CliProject, assert_operational_error
from tests.helpers.integration import write_local_rule_and_nested_test
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST


@pytest.mark.usefixtures("_invert_source_examples")
def test_rulepack_test_passes_when_local_nested_tests_pass_and_pack_fails(
    path_project: CliProject,
) -> None:
    write_local_rule_and_nested_test(path_project.root)

    exit_code, payload = path_project.run_json("test", "--json")

    assert exit_code == 0
    assert payload == {"rule-tests": {"ok": True, "skipped": None, "findings": []}}


@pytest.mark.usefixtures("_invert_source_examples")
def test_rulepack_test_reports_when_no_local_tests_exist_and_ignores_dependencies(
    path_project: CliProject,
) -> None:
    completed = path_project.run("test", "--json")

    assert completed.returncode == 0, completed.stderr
    assert "no local rule tests found" in completed.stderr
    assert json.loads(completed.stdout) == {
        "rule-tests": {
            "ok": True,
            "skipped": "no local rule tests found",
            "findings": [],
        }
    }


def test_rulepack_test_fails_when_local_examples_are_inverted_and_passes_when_fixed(
    tmp_project: CliProject,
) -> None:
    test_file = write_local_rule_and_nested_test(tmp_project.root)
    original = test_file.read_text(encoding="utf-8")
    test_file.write_text(INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8")

    failed = tmp_project.run("test")

    assert failed.returncode == 1
    assert "sample-error" in failed.stderr
    assert "x = 1" in failed.stderr

    test_file.write_text(original, encoding="utf-8")
    passed = tmp_project.run("test")

    assert passed.returncode == 0, passed.stderr


def test_rulepack_test_prints_the_messages_only_in_the_json_when_it_is_requested(
    tmp_project: CliProject,
) -> None:
    test_file = write_local_rule_and_nested_test(tmp_project.root)
    test_file.write_text(INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8")

    completed = tmp_project.run("test", "--json")

    assert completed.returncode == 1
    assert "sample-error" in completed.stdout
    assert completed.stderr == "test: rule-tests FAILED\n"


def test_rulepack_test_exits_two_when_config_is_invalid(
    tmp_project: CliProject,
) -> None:
    tmp_project.write_text(".rulepack.toml", "unknown_key = true\n")

    completed = tmp_project.run("test")

    assert_operational_error(
        completed,
        f"rulepack: {tmp_project.root / '.rulepack.toml'}: "
        "unknown_key: Extra inputs are not permitted",
    )
    assert completed.stderr == (
        f"rulepack: {tmp_project.root / '.rulepack.toml'}: "
        "unknown_key: Extra inputs are not permitted\n"
    )


def test_rulepack_test_exits_two_when_configured_test_dir_is_missing(
    tmp_project: CliProject,
) -> None:
    write_local_rule_and_nested_test(tmp_project.root)
    tmp_project.write_text(
        "lint/sgconfig.yml",
        "ruleDirs: [rules]\ntestConfigs:\n  - testDir: rule-testz\n",
    )

    completed = tmp_project.run("test")

    assert_operational_error(completed, "rulepack: Error: Cannot read rule directory")
    assert "rule-testz" in completed.stderr


@pytest.mark.usefixtures("_hide_ast_grep")
def test_rulepack_test_exits_two_when_ast_grep_is_missing(
    tmp_project: CliProject,
) -> None:
    write_local_rule_and_nested_test(tmp_project.root)

    completed = tmp_project.run("test")

    assert_operational_error(completed, "'ast-grep' was not found")


def test_rulepack_test_exits_two_when_test_yaml_is_malformed(
    tmp_project: CliProject,
) -> None:
    test_file = write_local_rule_and_nested_test(tmp_project.root)
    test_file.write_text("id: [\n", encoding="utf-8")

    completed = tmp_project.run("test")

    assert_operational_error(completed, "rulepack: Error: Cannot parse test case")
    assert test_file.name in completed.stderr
