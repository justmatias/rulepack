import pytest


def test_source_lint_passes_when_every_check_is_listed_and_named(lint_source_packs):
    exit_code, result = lint_source_packs()

    assert (exit_code, result) == (0, {"ok": True, "skipped": None, "findings": []})


@pytest.mark.usefixtures("_list_missing_check")
def test_source_lint_fails_naming_the_check_when_a_listed_check_has_no_file(
    lint_source_packs,
):
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert "pack 'source/core' is missing" in result["findings"][0]
    assert "typo-check.yml" in result["findings"][0]


@pytest.mark.usefixtures("_rename_check_id")
def test_source_lint_fails_when_a_check_id_differs_from_its_file_name(
    lint_source_packs,
):
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (1, False)
    assert result["findings"][0].endswith(
        "has renamed-check, but the file is named 'no-bare-except'"
    )


@pytest.mark.usefixtures("_add_unlisted_check")
def test_source_lint_warns_without_failing_when_a_check_is_in_no_pack(
    lint_source_packs,
):
    exit_code, result = lint_source_packs()

    assert (exit_code, result["ok"]) == (0, True)
    assert result["findings"] == [
        "warning: check 'no-isort-off' is in no pack; list it in a pack or in `private`"
    ]


@pytest.mark.usefixtures("_mark_unlisted_check_private")
def test_source_lint_does_not_warn_when_the_unlisted_check_is_private(
    lint_source_packs,
):
    exit_code, result = lint_source_packs()

    assert (exit_code, result["findings"]) == (0, [])


@pytest.mark.usefixtures("_remove_manifest")
def test_source_lint_skips_the_packs_step_when_there_is_no_manifest(
    lint_source_packs,
):
    exit_code, result = lint_source_packs()

    assert (exit_code, result["skipped"]) == (0, "no packs.toml")
