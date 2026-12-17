from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from rulepack.verify import source_packs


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


@pytest.mark.usefixtures("_mark_unlisted_check_private")
def test_source_lint_passes_when_the_unlisted_check_is_private(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_remove_manifest")
def test_validate_fails_when_there_is_no_manifest(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert exit_code == 1
    assert result["findings"][0].endswith("has no packs.toml")


@pytest.mark.usefixtures("_require_examples")
def test_strict_source_lint_passes_when_every_exported_check_has_both_examples(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_export_check_without_tests")
def test_source_lint_passes_when_an_exported_check_has_no_tests_by_default(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_export_check_without_tests", "_require_examples")
def test_strict_source_lint_fails_naming_both_sides_when_a_check_has_no_tests(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert exit_code == 1
    assert not result["ok"]
    assert result["findings"] == [
        "check 'sample-warning' has no valid example in the rule tests",
        "check 'sample-warning' has no invalid example in the rule tests",
    ]


@pytest.mark.usefixtures("_remove_invalid_examples", "_require_examples")
def test_strict_source_lint_fails_naming_the_side_when_one_side_is_missing(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (
        1,
        ["check 'sample-error' has no invalid example in the rule tests"],
    )


@pytest.mark.usefixtures("_split_examples_across_nested_files", "_require_examples")
def test_strict_source_lint_passes_when_examples_are_split_across_nested_files(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_mark_unlisted_check_private", "_require_examples")
def test_strict_source_lint_passes_when_only_a_private_check_has_no_tests(
    lint_source_packs: Callable[[], tuple[int, dict[str, Any]]],
) -> None:
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_link_rule_test_outside", "_require_examples")
def test_strict_source_lint_fails_when_a_rule_test_links_outside_the_source(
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


def test_pack_tests_combine_only_matching_ids_when_directories_overlap(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "tests"
    nested = parent / "sub"
    other = tmp_path / "other"
    nested.mkdir(parents=True)
    other.mkdir()
    (nested / "cases.yml").write_text(
        "id: outer\n---\nid: inner\n---\nid: unrelated\n", encoding="utf-8"
    )

    with patch.object(
        source_packs, "read_rule_documents", wraps=source_packs.read_rule_documents
    ) as read:
        files = source_packs.iter_pack_test_documents_by_file(
            {parent: {"outer"}, nested: {"inner"}, other: {"unrelated"}},
            source_root=tmp_path,
        )
        ids = [[case.id for case in cases] for cases in files]

    assert ids == [["outer", "inner"]]
    read.assert_called_once_with((nested / "cases.yml").resolve())
