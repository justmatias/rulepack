from rulepack.config import (
    ConfigError,
    PackReference,
    ResolvedConfig,
)

from .catalog import ALL_PACKS, MANIFEST_FILE_NAME, Pack, load_source_catalog
from .checks import collect_pack_checks
from .sources import Lock, LockEntry, fetch_commit, read_lock, resolve_source


def group_selected_packs(config: ResolvedConfig) -> dict[str, list[PackReference]]:
    """The selected packs grouped by source, in config order."""
    by_source: dict[str, list[PackReference]] = {}
    for reference in dict.fromkeys(config.values.packs):
        if reference.source not in config.values.sources:
            raise ConfigError(
                f"pack {reference.qualified!r}: no source named {reference.source!r}"
            )
        by_source.setdefault(reference.source, []).append(reference)
    return by_source


class PreviousPacksError(ConfigError):
    """The previous checkout is available but its packs cannot be built."""


def load_previous_packs(
    *,
    references: list[PackReference],
    old_entry: LockEntry | None,
    new_entry: LockEntry,
    proposed: dict[PackReference, Pack],
) -> dict[PackReference, Pack]:
    """Reuse unchanged packs and skip packs absent from the previous pin."""
    if old_entry == new_entry:
        return proposed
    if old_entry is None or not references:
        return {}
    root = fetch_commit(old_entry.git, old_entry.commit)
    if not (root / MANIFEST_FILE_NAME).exists():
        return {}
    try:
        catalog = load_source_catalog(root)
        available = [
            reference
            for reference in references
            if reference.name == ALL_PACKS or reference.name in catalog.manifest.packs
        ]
        return {
            pack.reference: pack
            for pack in catalog.build_packs(references=available).require_valid()
        }
    except ConfigError as error:
        raise PreviousPacksError(str(error)) from error


def load_packs(config: ResolvedConfig, lock: Lock | None = None) -> list[Pack]:
    """The selected packs at the pins in `lock`, or in the lock file by default.

    Fetches a locked commit the cache does not hold, and refuses a pack the source
    cannot build.
    """
    by_source = group_selected_packs(config)
    if not by_source:
        return []
    pins = read_lock(config.lock_file) if lock is None else lock
    packs: list[Pack] = []
    for source, references in by_source.items():
        resolved = resolve_source(
            name=source, source=config.values.sources[source], lock=pins
        )
        catalog = load_source_catalog(resolved.root)
        packs.extend(
            catalog.build_packs(
                references=references, commit=resolved.commit
            ).require_valid()
        )
    return packs


def load_proposed_packs(
    config: ResolvedConfig, lock: Lock
) -> dict[PackReference, Pack]:
    packs = load_packs(config, lock)
    collect_pack_checks(packs, config.values.pack_overrides)
    return {pack.reference: pack for pack in packs}
