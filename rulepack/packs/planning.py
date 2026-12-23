from functools import cache

from rulepack.config import ConfigError, GitSource, ResolvedConfig

from .checks import collect_pack_checks
from .loading import load_packs
from .sources import (
    Lock,
    LockEntry,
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


def resolve_lock(
    *,
    config: ResolvedConfig,
    previous: Lock,
    updates: dict[str, LockEntry] | None = None,
) -> Lock:
    """Resolve and validate git source pins without writing the lock file.

    When `updates` is omitted, pins every configured git source, reusing
    matching entries from `previous` and dropping removed sources. When
    `updates` is given, replaces only those entries in `previous`.
    """
    if updates is None:
        lock = Lock()
        refresh = cache(fetch_clone)
        for name, source in sorted(config.values.sources.items()):
            if not isinstance(source, GitSource):
                continue
            entry = previous.sources.get(name)
            if entry is None or not entry.matches(source):
                entry = LockEntry(
                    git=source.git,
                    ref=source.ref,
                    commit=read_commit_id(refresh(source.git), source.ref),
                )
            fetch_commit(entry.git, entry.commit)
            lock.sources[name] = entry
    else:
        lock = Lock(sources=previous.sources.copy())
        for name, entry in sorted(updates.items()):
            fetch_commit(entry.git, entry.commit)
            lock.sources[name] = entry
    packs = load_packs(config, lock)
    collect_pack_checks(packs, config.values.pack_overrides)
    return lock


def lock_project_sources(*, config: ResolvedConfig) -> Lock:
    """Resolve, validate, and write the lock file; return the written lock."""
    lock = resolve_lock(config=config, previous=read_lock(config.lock_file))
    write_lock(config.lock_file, lock)
    return lock
