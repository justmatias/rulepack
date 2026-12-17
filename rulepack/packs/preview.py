from rulepack.config import PackReference, ResolvedConfig

from .catalog import ALL_PACKS, Pack
from .loading import PreviousPacksError, group_selected_packs, load_previous_packs
from .planning import PlannedLock, plan_source_updates
from .sources import LockEntry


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


def render_proposed_packs(
    *, heading: str, error: PreviousPacksError, proposed: dict[PackReference, Pack]
) -> list[str]:
    """The proposed checks, for an old pin whose packs cannot be built to compare."""
    lines = [heading, f"  rule diff unavailable: {error}"]
    for reference, pack in proposed.items():
        lines.extend([
            f"  {reference.qualified}:",
            f"    checks: {', '.join(sorted(pack.checks))}",
        ])
    return lines


def preview_source_updates(*, config: ResolvedConfig, names: list[str]) -> str:
    """Preview pin and rule changes for the named git sources without writing."""
    planned = plan_source_updates(config=config, names=names)
    lines = compare_sources(config=config, planned=planned, sources=planned.updated)
    for name in sorted(planned.previous.sources.keys() - planned.lock.sources.keys()):
        lines.append(f"{name}: {planned.previous.sources[name].commit} -> (removed)")
    if not lines:
        return "No git sources to update.\n"
    return "\n".join(lines) + "\n"


def compare_sources(
    *, config: ResolvedConfig, planned: PlannedLock, sources: set[str]
) -> list[str]:
    selected = group_selected_packs(config)
    by_source = planned.packs_by_source
    lines: list[str] = []
    for source in sorted(sources):
        references = selected.get(source, [])
        proposed = by_source.get(source, {})
        old_entry = planned.previous.sources.get(source)
        new_entry = planned.lock.sources[source]
        heading = render_pin_heading(
            source=source, old_entry=old_entry, new_entry=new_entry
        )
        try:
            previous = load_previous_packs(
                references=references,
                old_entry=old_entry,
                new_entry=new_entry,
                proposed=proposed,
            )
        except PreviousPacksError as error:
            lines.extend(
                render_proposed_packs(heading=heading, error=error, proposed=proposed)
            )
            continue
        lines.extend(
            render_source_changes(
                heading=heading,
                references=references,
                previous=previous,
                proposed=proposed,
            )
        )
    return lines
