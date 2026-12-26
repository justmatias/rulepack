from rulepack.config import (
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
)

from .catalog import Pack, load_cached_source_catalog, load_source_catalog
from .checks import PackCheck, collect_pack_checks
from .sources import Lock, read_lock, resolve_source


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


def load_pack_checks(
    config: ResolvedConfig, lock: Lock | None = None
) -> dict[str, PackCheck]:
    """Every check of the selected packs, by ID, validated as one set."""
    return collect_pack_checks(
        build_selected_packs(config, lock), config.values.pack_overrides
    )


def build_selected_packs(config: ResolvedConfig, lock: Lock | None) -> list[Pack]:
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
        source_settings = config.values.sources[source]
        resolved = resolve_source(name=source, source=source_settings, lock=pins)
        # A path source has no commit: its files change in place.
        catalog = (
            load_cached_source_catalog(
                root=resolved.root, url=source_settings.git, commit=resolved.commit
            )
            if isinstance(source_settings, GitSource) and resolved.commit
            else load_source_catalog(resolved.root)
        )
        packs.extend(
            catalog.build_packs(
                references=references, commit=resolved.commit
            ).require_valid()
        )
    return packs
