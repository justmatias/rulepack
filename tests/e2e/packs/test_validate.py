import pytest

from tests.e2e.helpers import CliProject
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST


def test_source_lint_passes_when_the_source_is_valid(
    source_project: CliProject,
) -> None:
    exit_code, payload = source_project.run_json("packs", "validate", "--json")

    assert (exit_code, payload["packs"]) == (
        0,
        {"ok": True, "skipped": None, "findings": []},
    )


@pytest.mark.usefixtures("_add_unlisted_check")
def test_source_lint_fails_when_a_check_is_in_no_pack(
    source_project: CliProject,
) -> None:
    exit_code, payload = source_project.run_json("packs", "validate", "--json")

    assert (exit_code, payload["packs"]["ok"]) == (1, False)
    assert payload["packs"]["findings"] == [
        "check 'sample-warning' is in no pack; list it in a pack or in `private`"
    ]


@pytest.mark.usefixtures("_add_unlisted_check")
def test_validate_prints_the_messages_only_in_the_json_when_it_is_requested(
    source_project: CliProject,
) -> None:
    completed = source_project.run("packs", "validate", "--json")

    assert completed.returncode == 1
    assert "check 'sample-warning' is in no pack" in completed.stdout
    assert completed.stderr == "packs validate: packs FAILED\n"


def test_validate_reports_json_when_yaml_is_malformed(
    source_project: CliProject,
) -> None:
    source_project.write_text("lint/rules/broken.yml", "id: [")

    exit_code, payload = source_project.run_json("packs", "validate", "--json")

    assert exit_code == 1
    assert not payload["packs"]["ok"]
    assert "broken.yml" in payload["packs"]["findings"][0]


def test_validate_fails_on_inverted_examples_and_passes_when_fixed(
    source_project: CliProject,
) -> None:
    test_path = "lint/rule-tests/sample-error-test.yml"
    original = source_project.read_text(test_path)
    source_project.write_text(test_path, INVERTED_SAMPLE_ERROR_TEST)

    failed = source_project.run("packs", "validate")

    assert failed.returncode == 1
    assert "sample-error" in failed.stderr
    assert "x = 1" in failed.stderr

    source_project.write_text(test_path, original)
    passed = source_project.run("packs", "validate")

    assert passed.returncode == 0, passed.stderr


@pytest.mark.usefixtures("_make_ast_grep_unlaunchable")
def test_validate_reports_a_finding_when_ast_grep_fails_to_start(
    source_project: CliProject,
) -> None:
    exit_code, payload = source_project.run_json("packs", "validate", "--json")

    assert (exit_code, payload["packs"]["ok"]) == (1, False)
    assert "unlaunchable-ast-grep" in payload["packs"]["findings"][0]
