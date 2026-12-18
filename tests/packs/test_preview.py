from rulepack.config import PackReference
from rulepack.packs.loading import load_previous_packs
from rulepack.packs.preview import render_source_changes

from .conftest import LockEntryFactory, PackFactory


def test_previous_packs_reuse_the_proposal_when_the_pin_is_unchanged(
    *,
    lock_entry_factory: type[LockEntryFactory],
    pack_factory: type[PackFactory],
) -> None:
    reference = PackReference(source="team", name="python-core")
    pack = pack_factory.build(reference=reference, checks={})
    entry = lock_entry_factory.build()

    assert load_previous_packs(
        references=[reference],
        old_entry=entry,
        new_entry=entry,
        proposed={reference: pack},
    ) == {reference: pack}


def test_preview_lists_named_packs_first_when_a_wildcard_spans_changed_pins(
    pack_factory: type[PackFactory],
) -> None:
    named, retired, added, wildcard = [
        PackReference(source="team", name=name)
        for name in ("named", "retired", "added", "*")
    ]
    packs = {
        reference: pack_factory.build(reference=reference, checks={})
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
