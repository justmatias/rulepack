import tomlkit

from rulepack.config import GitSource, PackReference
from rulepack.packs.edits import add_selection, remove_selection, update_refs


def test_preserves_empty_document_when_adding_a_source() -> None:
    original = tomlkit.document()
    assert not original
    selected = add_selection(
        document=original,
        missing=[PackReference.parse("new/python")],
        sources={"new": GitSource(git="repo", ref="main")},
    )
    assert not original
    assert selected["packs"] == ["new/python"]
    assert selected["sources"]["new"] == {"git": "repo", "ref": "main"}


def test_preserves_comment_when_updating_a_ref() -> None:
    original = '[sources]\nteam = { git = "repo", ref = "v1" } # keep\n'
    selection = tomlkit.parse(original)
    upgraded = update_refs(selection, {"team": "v2"})
    assert selection.as_string() == original
    assert upgraded.as_string() == original.replace('"v1"', '"v2"')


def test_preserves_input_when_removing_the_last_pack() -> None:
    original = 'packs = ["team/python"]\n[sources.team]\npath = "."\n'
    selection = tomlkit.parse(original)
    removed = remove_selection(
        document=selection,
        removed={PackReference.parse("team/python")},
        unused={"team"},
    )
    assert selection.as_string() == original
    assert removed["packs"] == []
    assert "team" not in removed["sources"]


def test_preserves_other_entry_and_comments_when_removing_from_mixed_packs(
    mixed_pack_removal: tuple[str, str | dict[str, str], str],
) -> None:
    reference, survivor, comment = mixed_pack_removal
    original = (
        "# Keep header\n"
        "packs = [\n"
        '  { source = "team", name = "core" }, # inline\n'
        '  "other/extra", # keep string\n'
        "]\n"
        '[sources.team]\npath = "."\n'
        '[sources.other]\npath = "../other"\n'
    )
    selection = tomlkit.parse(original)

    assert selection.as_string() == original
    requested = PackReference.parse(reference)
    removed = remove_selection(
        document=selection, removed={requested}, unused={requested.source}
    )

    assert selection.as_string() == original
    assert "# Keep header" in removed.as_string()
    assert comment in removed.as_string()
    assert removed["packs"] == [survivor]
    assert list(removed["sources"]) == [PackReference.model_validate(survivor).source]
