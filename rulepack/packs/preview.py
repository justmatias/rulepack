from rulepack.config import PackReference, ResolvedConfig

from .checks import load_proposed_packs
from .fetch import fetch_commit
from .lock import LockEntry, read_lock
from .manifest import MANIFEST_FILE_NAME
from .sources import (
    ALL_PACKS,
    Pack,
    build_pack,
    expand_pack_references,
    group_selected_packs,
    load_source_catalog,
    lock_sources,
)


def load_previous_packs(
    *, references: list[PackReference], entry: LockEntry | None
) -> dict[PackReference, Pack]:
    """The selected packs at the old pin, skipping any that commit lacks."""
    if entry is None or not references:
        return {}
    root = fetch_commit(entry.git, entry.commit)
    if not (root / MANIFEST_FILE_NAME).exists():
        return {}
    catalog = load_source_catalog(root)
    return {
        reference: build_pack(reference=reference, catalog=catalog)
        for reference in expand_pack_references(references, catalog.manifest)
        if reference.name in catalog.manifest.packs
    }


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


def render_source_changes(
    *,
    source: str,
    references: list[PackReference],
    old_entry: LockEntry | None,
    new_entry: LockEntry,
    proposed: dict[PackReference, Pack],
) -> list[str]:
    old_label = old_entry.commit if old_entry else "(unlocked)"
    new_label = new_entry.commit
    if old_entry and old_entry.ref != new_entry.ref:
        old_label = f"{old_entry.ref} ({old_label})"
        new_label = f"{new_entry.ref} ({new_label})"
    lines = [f"{source}: {old_label} -> {new_label}"]
    new_packs = {
        reference: pack
        for reference, pack in proposed.items()
        if reference.source == source
    }
    old_packs = (
        new_packs
        if old_entry == new_entry
        else load_previous_packs(references=references, entry=old_entry)
    )
    named = [reference for reference in references if reference.name != ALL_PACKS]
    for reference in dict.fromkeys([*named, *old_packs, *new_packs]):
        lines.extend(
            render_pack_changes(
                reference=reference,
                previous=old_packs.get(reference),
                proposed=new_packs.get(reference),
            )
        )
    return lines


def render_update_preview(config: ResolvedConfig, sources: set[str]) -> str:
    if not sources:
        return "No git sources to update.\n"

    selected = group_selected_packs(config)
    previous = read_lock(config.lock_file)
    proposed = lock_sources(
        config=config, update=sources, previous=previous, selected_only=True
    )
    proposed_packs = load_proposed_packs(config, proposed)
    lines = []
    for source in sorted(sources):
        lines.extend(
            render_source_changes(
                source=source,
                references=selected.get(source, []),
                old_entry=previous.sources.get(source),
                new_entry=proposed.sources[source],
                proposed=proposed_packs,
            )
        )
    return "\n".join(lines) + "\n"
