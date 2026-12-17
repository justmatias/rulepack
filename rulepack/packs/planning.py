from functools import cache

from pydantic import Field

from rulepack.config import (
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
    StrictModel,
)

from .catalog import Pack
from .loading import load_proposed_packs
from .sources import (
    Lock,
    LockEntry,
    SourceArgument,
    SourceDescription,
    configure_sources,
    describe_sources,
    fetch_clone,
    fetch_commit,
    read_commit_id,
    read_lock,
    write_lock,
)


def select_git_sources(
    config: ResolvedConfig, names: list[str]
) -> dict[str, GitSource]:
    """The named git sources, or every git source when none is named."""
    git_sources = {
        name: source
        for name, source in config.values.sources.items()
        if isinstance(source, GitSource)
    }
    if unknown := sorted(set(names) - git_sources.keys()):
        raise ConfigError(f"no git source named {', '.join(unknown)}")
    return {name: git_sources[name] for name in names or git_sources}


class PlannedLock(StrictModel):
    updated: set[str] = Field(description="Git sources re-resolved to their ref.")
    previous: Lock = Field(description="Lock file contents before resolving sources.")
    lock: Lock = Field(description="Validated lock ready to write or preview.")
    proposed_packs: dict[PackReference, Pack] = Field(
        description="Selected packs validated against the proposed lock."
    )

    @property
    def packs_by_source(self) -> dict[str, dict[PackReference, Pack]]:
        grouped: dict[str, dict[PackReference, Pack]] = {}
        for reference, pack in self.proposed_packs.items():
            grouped.setdefault(reference.source, {})[reference] = pack
        return grouped

    @property
    def changed_sources(self) -> set[str]:
        return {
            name
            for name in self.updated
            if self.previous.sources.get(name) != self.lock.sources[name]
        }


def lock_sources(
    *,
    config: ResolvedConfig,
    update: set[str],
    previous: Lock,
    selected_only: bool = False,
    pins: dict[str, str] | None = None,
) -> Lock:
    """Pin every git source: keep unchanged pins, re-resolve the ones in `update`."""
    lock = Lock(sources=previous.sources.copy()) if selected_only else Lock()
    refresh = cache(fetch_clone)
    for name, source in sorted(config.values.sources.items()):
        if not isinstance(source, GitSource):
            continue
        if selected_only and name not in update:
            continue
        entry = previous.sources.get(name)
        if entry is None or not entry.matches(source) or name in update:
            entry = LockEntry(
                git=source.git,
                ref=source.ref,
                commit=pins[name]
                if pins is not None
                else read_commit_id(refresh(source.git), source.ref),
            )
        fetch_commit(entry.git, entry.commit)
        lock.sources[name] = entry
    return lock


def plan_source_lock(
    *,
    config: ResolvedConfig,
    update: set[str],
    selected_only: bool,
    previous: Lock | None = None,
    pins: dict[str, str] | None = None,
) -> PlannedLock:
    """Resolve and validate the proposed lock without writing it."""
    previous_lock = read_lock(config.lock_file) if previous is None else previous
    lock = lock_sources(
        config=config,
        update=update,
        previous=previous_lock,
        selected_only=selected_only,
        pins=pins,
    )
    return PlannedLock(
        updated=update,
        previous=previous_lock,
        lock=lock,
        proposed_packs=load_proposed_packs(config, lock),
    )


def plan_source_updates(*, config: ResolvedConfig, names: list[str]) -> PlannedLock:
    """Plan re-resolving the named git sources, or every git source when none is named."""
    return plan_source_lock(
        config=config,
        update=set(select_git_sources(config, names)),
        selected_only=bool(names),
    )


def lock_project_sources(*, config: ResolvedConfig) -> Lock:
    """Resolve, validate, and write the lock file; return the written lock."""
    planned = plan_source_lock(config=config, update=set(), selected_only=False)
    write_lock(config.lock_file, planned.lock)
    return planned.lock


def update_project_sources(*, config: ResolvedConfig, names: list[str]) -> Lock:
    """Re-resolve, validate, and write the named (or all) git sources' pins."""
    planned = plan_source_updates(config=config, names=names)
    write_lock(config.lock_file, planned.lock)
    return planned.lock


def describe_configured_sources(
    config: ResolvedConfig, arguments: list[SourceArgument]
) -> dict[str, SourceDescription]:
    configured = configure_sources(config, arguments)
    configured.values.sources = {
        source.name: configured.values.sources[source.name] for source in arguments
    }
    lock = lock_sources(
        config=configured,
        update=set(),
        previous=read_lock(config.lock_file),
    )
    return describe_sources(configured, lock)
