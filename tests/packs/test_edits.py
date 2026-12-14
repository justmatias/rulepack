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


def test_preserves_comments_and_other_entries_when_removing_inline_or_mixed_packs() -> None:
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

    removed_inline = remove_selection(
        document=selection,
        removed={PackReference.parse("team/core")},
        unused={"team"},
    )
    assert "# Keep header" in removed_inline.as_string()
    assert "# keep string" in removed_inline.as_string()
    assert removed_inline["packs"] == ["other/extra"]
    assert list(removed_inline["sources"]) == ["other"]

    removed_string = remove_selection(
        document=selection,
        removed={PackReference.parse("other/extra")},
        unused={"other"},
    )
    assert "# Keep header" in removed_string.as_string()
    assert "# inline" in removed_string.as_string()
    assert removed_string["packs"] == [{"source": "team", "name": "core"}]
    assert list(removed_string["sources"]) == ["team"]
