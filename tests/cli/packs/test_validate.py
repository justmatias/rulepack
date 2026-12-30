from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.cli.helpers import RunCommand
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST


def test_source_lint_passes_when_the_source_is_valid(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result) == (0, {"ok": True, "skipped": None, "findings": []})


@pytest.mark.usefixtures("_add_unlisted_check")
def test_source_lint_fails_when_a_check_is_in_no_pack(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert result["findings"] == [
        "check 'sample-warning' is in no pack; list it in a pack or in `private`"
    ]


def test_validate_reports_json_when_yaml_is_malformed(
    source_work: Path, lint_source_packs: Callable[[], tuple[int, dict[str, Any]]]
) -> None:
    (source_work / "lint/rules/broken.yml").write_text("id: [", encoding="utf-8")

    code, result = lint_source_packs()

    assert code == 1
    assert not result["ok"]
    assert "broken.yml" in result["findings"][0]


def test_validate_fails_on_inverted_examples_and_passes_when_fixed(
    source_work: Path, run_rulepack: RunCommand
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


@pytest.mark.usefixtures("_make_ast_grep_unlaunchable")
def test_validate_reports_a_finding_when_ast_grep_fails_to_start(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    code, result = lint_source_packs()

    assert (code, result["ok"]) == (1, False)
    assert "unlaunchable-ast-grep" in result["findings"][0]
