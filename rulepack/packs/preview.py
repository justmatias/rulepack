from rulepack.config import ResolvedConfig

from .fetch import fetch_commit
from .lock import LockEntry, read_lock
from .manifest import MANIFEST_FILE_NAME
from .sources import (
    Pack,
    build_pack,
    group_selected_packs,
    load_source_catalog,
    lock_sources,
)


def load_preview_packs(
    *, source: str, names: list[str], entry: LockEntry | None
) -> dict[str, Pack]:
    if entry is None or not names:
        return {}
    root = fetch_commit(entry.git, entry.commit)
    if not (root / MANIFEST_FILE_NAME).exists():
        return {}
    catalog = load_source_catalog(root)
    return {
        name: build_pack(source, name, catalog.manifest, catalog.discovered)
        for name in names
        if name in catalog.manifest.packs
    }


def render_pack_changes(
    qualified_name: str, previous: Pack | None, proposed: Pack | None
) -> list[str]:
    heading = f"  {qualified_name}:"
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
    source: str, names: list[str], old_entry: LockEntry | None, new_entry: LockEntry
) -> list[str]:
    old_label = old_entry.commit if old_entry else "(unlocked)"
    new_label = new_entry.commit
    if old_entry and old_entry.ref != new_entry.ref:
        old_label = f"{old_entry.ref} ({old_label})"
        new_label = f"{new_entry.ref} ({new_label})"
    lines = [f"{source}: {old_label} -> {new_label}"]
    old_packs = load_preview_packs(source=source, names=names, entry=old_entry)
    new_packs = (
        old_packs
        if old_entry == new_entry
        else load_preview_packs(source=source, names=names, entry=new_entry)
    )
    for name in names:
        lines.extend(
            render_pack_changes(
                f"{source}/{name}", old_packs.get(name), new_packs.get(name)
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
    lines = []
    for source in sorted(sources):
        lines.extend(
            render_source_changes(
                source,
                selected.get(source, []),
                previous.sources.get(source),
                proposed.sources[source],
            )
        )
    return "\n".join(lines) + "\n"
