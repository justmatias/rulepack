import re
from collections.abc import Iterable
from functools import cache
from typing import NamedTuple, Self

import tomlkit
from pydantic import Field

from rulepack.config import CONFIG_FILE_NAME, ConfigError, GitSource, ResolvedConfig
from rulepack.utils import StrictModel, write_text_atomically

from .loading import load_pack_checks
from .sources import (
    Lock,
    LockEntry,
    fetch_clone,
    fetch_commit,
    list_ref_names,
    pin_source,
    write_lock,
)

__all__ = ["SourceUpgrade", "lock_project_sources", "upgrade_sources"]

_VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class _Version(NamedTuple):
    """A version tag, in comparison order.

    `is_stable` is last, so a prerelease sorts below its stable version.
    """

    major: int
    minor: int
    patch: int
    is_stable: bool

    @classmethod
    def parse(cls, tag: str) -> Self | None:
        match = _VERSION_PATTERN.fullmatch(tag)
        if match is None:
            return None
        major, minor, patch, prerelease = match.groups()
        return cls(int(major), int(minor), int(patch), prerelease is None)


class SourceUpgrade(StrictModel):
    name: str = Field(description="Source name.")
    previous: LockEntry | GitSource = Field(
        description="Old lock entry, or the config's source if unlocked."
    )
    current: LockEntry = Field(description="New lock entry.")


def _select_git_sources(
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


def _validate_lock(
    *, config: ResolvedConfig, lock: Lock, entries: Iterable[LockEntry]
) -> None:
    """Fetch `entries` into the cache and validate selected packs against `lock`."""
    for entry in entries:
        fetch_commit(entry.git, entry.commit)
    load_pack_checks(config, lock)


def _choose_newest_tag(ref: str, tags: set[str]) -> str | None:
    """The newest stable version tag for `ref`, or `None` when `ref` is not a version."""
    current = _Version.parse(ref)
    if current is None:
        return None
    newer = {
        tag: version
        for tag in sorted(tags)
        if (version := _Version.parse(tag)) and version.is_stable and version > current
    }
    return max(newer, key=newer.__getitem__, default=ref)


def _resolve_newest_pins(
    git_sources: dict[str, GitSource], previous: Lock
) -> dict[str, LockEntry]:
    """The pin each branch or version source should have after an upgrade."""
    pins: dict[str, LockEntry] = {}
    refresh = cache(fetch_clone)
    list_refs = cache(list_ref_names)
    for name, source in sorted(git_sources.items()):
        clone = refresh(source.git)
        tags = list_refs(clone, "refs/tags")
        # git prefers a tag over a branch of the same name.
        if source.ref in list_refs(clone, "refs/heads") - tags:
            pins[name] = pin_source(clone, source)
            continue
        newest = _choose_newest_tag(source.ref, tags)
        if newest is None:
            continue
        upgraded = source.model_copy(update={"ref": newest})
        locked = previous.sources.get(name)
        # A tag keeps its locked commit, even if the tag has moved since.
        if locked is not None and locked.matches(upgraded):
            pins[name] = locked
        else:
            pins[name] = pin_source(clone, upgraded)
    return pins


def _update_config_refs(config: ResolvedConfig, refs: dict[str, str]) -> None:
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(path.read_bytes().decode("utf-8"))
    for name, ref in refs.items():
        document["sources"][name]["ref"] = ref
    write_text_atomically(path=path, text=document.as_string())


def lock_project_sources(*, config: ResolvedConfig) -> Lock:
    """Resolve, validate, and write the lock file; return the written lock."""
    previous = Lock.read(config.lock_file)
    refresh = cache(fetch_clone)
    lock = Lock()
    for name, source in sorted(_select_git_sources(config, []).items()):
        entry = previous.sources.get(name)
        if entry is None or not entry.matches(source):
            entry = pin_source(refresh(source.git), source)
        lock.sources[name] = entry
    _validate_lock(config=config, lock=lock, entries=lock.sources.values())
    write_lock(config.lock_file, lock)
    return lock


def upgrade_sources(
    *, config: ResolvedConfig, names: list[str], dry_run: bool
) -> list[SourceUpgrade]:
    """Move the named git sources to their newest versions; return the changed ones."""
    git_sources = _select_git_sources(config, names)
    previous = Lock.read(config.lock_file)
    pins = _resolve_newest_pins(git_sources, previous)
    # A ref can move in the config while the lock already pins the new one.
    moved_refs = {
        name: entry.ref
        for name, entry in pins.items()
        if entry.ref != git_sources[name].ref
    }
    changed = {
        name: entry
        for name, entry in pins.items()
        if previous.sources.get(name) != entry
    }
    upgraded_sources = config.values.sources | {
        name: git_sources[name].model_copy(update={"ref": ref})
        for name, ref in moved_refs.items()
    }
    upgraded_values = config.values.model_copy(update={"sources": upgraded_sources})
    upgraded_config = config.model_copy(update={"values": upgraded_values})
    lock = Lock(sources=previous.sources | changed)
    _validate_lock(config=upgraded_config, lock=lock, entries=changed.values())
    upgrades = [
        SourceUpgrade(
            name=name,
            previous=previous.sources.get(name, git_sources[name]),
            current=entry,
        )
        for name, entry in changed.items()
    ]
    if dry_run:
        return upgrades
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if moved_refs:
        _update_config_refs(config, moved_refs)
    if upgrades:
        write_lock(config.lock_file, lock)
    return upgrades
