from rulepack.config import ConfigError, PackReference, ResolvedConfig

from .fetch import fetch_commit
from .lock import Lock, LockEntry
from .sources import (
    ALL_PACKS,
    Pack,
    group_selected_packs,
    load_previous_packs,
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


def render_proposed_packs(
    *, heading: str, error: ConfigError, proposed: dict[PackReference, Pack]
) -> list[str]:
    """The proposed checks, for an old pin whose packs cannot be built to compare."""
    lines = [heading, f"  rule diff unavailable: {error}"]
    for reference, pack in proposed.items():
        lines.extend([
            f"  {reference.qualified}:",
            f"    checks: {', '.join(sorted(pack.checks))}",
        ])
    return lines


def render_update_preview(
    *,
    config: ResolvedConfig,
    sources: set[str],
    previous: Lock,
    proposed: Lock,
    proposed_packs: dict[PackReference, Pack],
) -> str:
    lines = compare_sources(
        config=config,
        sources=sources,
        previous=previous,
        proposed=proposed,
        proposed_packs=proposed_packs,
    )
    for name in sorted(previous.sources.keys() - proposed.sources.keys()):
        lines.append(f"{name}: {previous.sources[name].commit} -> (removed)")
    if not lines:
        return "No git sources to update.\n"
    return "\n".join(lines) + "\n"


def compare_sources(
    *,
    config: ResolvedConfig,
    sources: set[str],
    previous: Lock,
    proposed: Lock,
    proposed_packs: dict[PackReference, Pack],
) -> list[str]:
    selected = group_selected_packs(config)
    return [
        line
        for source in sorted(sources)
        for line in compare_source(
            source=source,
            references=selected.get(source, []),
            old_entry=previous.sources.get(source),
            new_entry=proposed.sources[source],
            proposed={
                reference: pack
                for reference, pack in proposed_packs.items()
                if reference.source == source
            },
        )
    ]


def compare_source(
    *,
    source: str,
    references: list[PackReference],
    old_entry: LockEntry | None,
    new_entry: LockEntry,
    proposed: dict[PackReference, Pack],
) -> list[str]:
    heading = render_pin_heading(
        source=source, old_entry=old_entry, new_entry=new_entry
    )
    if old_entry == new_entry:
        previous = proposed
    elif old_entry is None or not references:
        previous = {}
    else:
        # Outside the handler, so a git failure still stops the command.
        root = fetch_commit(old_entry.git, old_entry.commit)
        try:
            previous = load_previous_packs(references=references, root=root)
        except ConfigError as error:
            return render_proposed_packs(
                heading=heading, error=error, proposed=proposed
            )
    return render_source_changes(
        heading=heading, references=references, previous=previous, proposed=proposed
    )
