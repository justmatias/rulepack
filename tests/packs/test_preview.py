from rulepack.config import PackReference
from rulepack.packs import Pack
from rulepack.packs.preview import render_source_changes


def test_preview_lists_named_packs_first_when_a_wildcard_spans_changed_pins() -> None:
    named, retired, added, wildcard = [
        PackReference(source="team", name=name)
        for name in ("named", "retired", "added", "*")
    ]
    packs = {
        reference: Pack(reference=reference, checks={}, test_directories=())
        for reference in (named, retired, added)
    }

    assert render_source_changes(
        heading="team: old -> new",
        references=[wildcard, named],
        previous={retired: packs[retired], named: packs[named]},
        proposed={added: packs[added], named: packs[named]},
    ) == [
        "team: old -> new",
        "  team/named:",
        "    no rule changes",
        "  team/retired: missing from proposed commit",
        "  team/added:",
        "    no rule changes",
    ]
