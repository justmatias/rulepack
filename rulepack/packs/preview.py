from rulepack.config import PackReference, ResolvedConfig

from .checks import load_proposed_packs
from .lock import Lock, LockEntry, read_lock
from .sources import (
    ALL_PACKS,
    Pack,
    group_selected_packs,
    load_previous_packs,
    lock_sources,
)


def render_pack_changes(
    *, reference: PackReference, previous: Pack | None, proposed: Pack | None
) -> list[str]:
    heading = f"  {reference.qualified}:"
    if proposed is None:
        heading += " missing from proposed commit"
    previous_checks = previous.checks if previous else {}
    proposed_checks = proposed.checks if proposed else {}
    changes = {
        "added": proposed_checks.keys() - previous_checks.keys(),
        "removed": previous_checks.keys() - proposed_checks.keys(),
        "changed": {
            check
            for check in previous_checks.keys() & proposed_checks.keys()
            if previous_checks[check] != proposed_checks[check]
        },
    }
    details = [
        f"    {label}: {', '.join(sorted(checks))}"
        for label, checks in changes.items()
        if checks
    ]
    if not details and proposed is not None:
        details.append("    no rule changes")
    return [heading, *details]


def render_pin_heading(
    *, source: str, old_entry: LockEntry | None, new_entry: LockEntry
) -> str:
    old_label = old_entry.commit if old_entry else "(unlocked)"
    new_label = new_entry.commit
    if old_entry and old_entry.ref != new_entry.ref:
        old_label = f"{old_entry.ref} ({old_label})"
        new_label = f"{new_entry.ref} ({new_label})"
    return f"{source}: {old_label} -> {new_label}"


def render_source_changes(
    *,
    heading: str,
    references: list[PackReference],
    previous: dict[PackReference, Pack],
    proposed: dict[PackReference, Pack],
) -> list[str]:
    lines = [heading]
    named = [reference for reference in references if reference.name != ALL_PACKS]
    for reference in dict.fromkeys([*named, *previous, *proposed]):
        lines.extend(
            render_pack_changes(
                reference=reference,
                previous=previous.get(reference),
                proposed=proposed.get(reference),
            )
        )
    return lines


def render_update_preview(config: ResolvedConfig, sources: set[str]) -> str:
    if not sources:
        return "No git sources to update.\n"

    previous = read_lock(config.lock_file)
    proposed = lock_sources(
        config=config, update=sources, previous=previous, selected_only=True
    )
    lines = compare_sources(
        config=config, sources=sources, previous=previous, proposed=proposed
    )
    return "\n".join(lines) + "\n"


def compare_sources(
    *, config: ResolvedConfig, sources: set[str], previous: Lock, proposed: Lock
) -> list[str]:
    selected = group_selected_packs(config)
    proposed_packs = load_proposed_packs(config, proposed)
    lines = []
    for source in sorted(sources):
        references = selected.get(source, [])
        old_entry = previous.sources.get(source)
        new_entry = proposed.sources[source]
        new_packs = {
            reference: pack
            for reference, pack in proposed_packs.items()
            if reference.source == source
        }
        old_packs = (
            new_packs
            if old_entry == new_entry
            else load_previous_packs(references=references, entry=old_entry)
        )
        lines.extend(
            render_source_changes(
                heading=render_pin_heading(
                    source=source, old_entry=old_entry, new_entry=new_entry
                ),
                references=references,
                previous=old_packs,
                proposed=new_packs,
            )
        )
    return lines
