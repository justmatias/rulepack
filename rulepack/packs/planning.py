from pydantic import Field

from rulepack.config import (
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
    StrictModel,
)

from .checks import load_proposed_packs
from .lock import Lock, read_lock
from .sources import Pack, lock_sources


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
    def changed_sources(self) -> set[str]:
        return {
            name
            for name in self.updated
            if self.previous.sources.get(name) != self.lock.sources[name]
        }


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
