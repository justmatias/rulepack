from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from rulepack.packs.catalog import building
from rulepack.verify import check_source_packs
from tests.helpers import INVERTED_SAMPLE_ERROR_TEST


def test_source_lint_passes_when_every_check_is_listed(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result) == (0, {"ok": True, "skipped": None, "findings": []})


@pytest.mark.usefixtures("_list_missing_check")
def test_source_lint_fails_naming_the_check_when_a_listed_check_has_no_file(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "pack 'source/core' is missing" in result["findings"][0]
    assert "typo-check" in result["findings"][0]


@pytest.mark.usefixtures("_rename_check_file")
def test_source_lint_passes_when_the_file_name_differs_from_the_check_id(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_add_unlisted_check")
def test_source_lint_fails_when_a_check_is_in_no_pack(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert result["findings"] == [
        "check 'sample-warning' is in no pack; list it in a pack or in `private`"
    ]


@pytest.mark.usefixtures("_remove_manifest")
def test_validate_fails_when_there_is_no_manifest(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert exit_code == 1
    assert result["findings"][0].endswith("has no packs.toml")


def test_source_lint_passes_when_every_exported_check_has_both_examples(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_export_check_without_tests")
def test_source_lint_fails_naming_both_sides_when_a_check_has_no_tests(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert exit_code == 1
    assert not result["ok"]
    assert result["findings"] == [
        "check 'sample-warning' has no valid example in the rule tests",
        "check 'sample-warning' has no invalid example in the rule tests",
    ]


@pytest.mark.usefixtures("_remove_invalid_examples")
def test_source_lint_fails_naming_the_side_when_one_side_is_missing(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (
        1,
        ["check 'sample-error' has no invalid example in the rule tests"],
    )


@pytest.mark.usefixtures("_split_examples_across_nested_files")
def test_source_lint_passes_when_examples_are_split_across_nested_files(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_mark_unlisted_check_private")
def test_source_lint_passes_when_only_a_private_check_has_no_tests(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_link_rule_test_outside")
def test_source_lint_fails_when_a_rule_test_links_outside_the_source(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert exit_code == 1
    assert "rule test escapes the source" in result["findings"][0]


@pytest.mark.usefixtures("_write_invalid_pack_manifest")
def test_source_lint_fails_naming_manifest_when_pack_name_is_invalid(
    *,
    bad_pack_name: str,
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "packs.toml" in result["findings"][0]
    assert repr(bad_pack_name) in result["findings"][0]


@pytest.mark.usefixtures("_nest_rule_test_folders")
def test_source_lint_reads_a_rule_test_once_when_two_test_folders_reach_it(
    source_work: Path,
) -> None:
    nested = source_work / "lint" / "rule-tests" / "nested" / "sample-error-test.yml"

    with patch.object(
        building, "read_rule_documents", wraps=building.read_rule_documents
    ) as read:
        result = check_source_packs(source_work)

    assert result.messages == []
    assert [call.args[0] for call in read.call_args_list].count(nested.resolve()) == 1


def test_validate_reports_json_when_yaml_is_malformed(
    source_work: Path, lint_source_packs: Callable[[], tuple[int, dict[str, Any]]]
) -> None:
    (source_work / "lint/rules/broken.yml").write_text("id: [", encoding="utf-8")

    code, result = lint_source_packs()

    assert code == 1
    assert not result["ok"]
    assert "broken.yml" in result["findings"][0]


def test_validate_fails_on_inverted_examples_and_passes_when_fixed(
    source_work: Path,
    run_rulepack: Callable[..., Any],
) -> None:
    test_file = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    original = test_file.read_text(encoding="utf-8")
    test_file.write_text(INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8")

    failed = run_rulepack("packs", "validate", working_directory=source_work)

    assert failed.returncode == 1
    assert "sample-error" in failed.stderr
    assert "x = 1" in failed.stderr

    test_file.write_text(original, encoding="utf-8")
    passed = run_rulepack("packs", "validate", working_directory=source_work)

    assert passed.returncode == 0, passed.stderr


def test_validate_uses_explicit_sgconfig_when_present(
    source_work: Path,
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    custom_tests = source_work / "lint" / "custom-tests"
    custom_tests.mkdir()
    (custom_tests / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n  - testDir: custom-tests\n",
        encoding="utf-8",
    )

    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "sample-error" in result["findings"][0]


def test_validate_reports_a_finding_when_ast_grep_cannot_run_the_tests(
    source_work: Path,
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n"
        "testConfigs:\n  - testDir: rule-tests\n  - testDir: missing-tests\n",
        encoding="utf-8",
    )

    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "missing-tests" in result["findings"][0]


@pytest.mark.usefixtures("_hide_ast_grep")
def test_validate_reports_a_finding_when_ast_grep_is_missing(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "'ast-grep' was not found" in result["findings"][0]


@pytest.mark.usefixtures("_fail_process_launch")
def test_validate_reports_a_finding_when_ast_grep_fails_to_start(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "ast-grep" in result["findings"][0]
    assert "missing executable" in result["findings"][0]


def test_validate_fails_when_severity_off_rule_has_inverted_examples(
    source_work: Path,
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    rule_file = source_work / "lint" / "rules" / "sample-error.yml"
    rule_file.write_text(
        rule_file.read_text(encoding="utf-8").replace(
            "severity: error", "severity: off"
        ),
        encoding="utf-8",
    )
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )

    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "sample-error" in result["findings"][0]


def test_validate_passes_when_manifest_has_only_empty_packs_and_no_tests(
    tmp_path: Path,
    run_rulepack: Callable[..., Any],
) -> None:
    (tmp_path / "packs.toml").write_text(
        "[packs.empty]\nchecks = []\n", encoding="utf-8"
    )

    completed = run_rulepack("packs", "validate", working_directory=tmp_path)

    assert completed.returncode == 0, completed.stderr
