import re
from functools import cache
from typing import NamedTuple, Self

import tomlkit
from pydantic import Field

from rulepack.config import CONFIG_FILE_NAME, GitSource, ResolvedConfig
from rulepack.utils import StrictModel, write_text_atomically

from .planning import resolve_lock, select_git_sources
from .sources import (
    Lock,
    LockEntry,
    fetch_clone,
    list_ref_names,
    pin_source,
    write_lock,
)

VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class Version(NamedTuple):
    """A version tag, in comparison order.

    `is_stable` is last, so a prerelease sorts below its stable version.
    """

    major: int
    minor: int
    patch: int
    is_stable: bool

    @classmethod
    def parse(cls, tag: str) -> Self | None:
        match = VERSION_PATTERN.fullmatch(tag)
        if match is None:
            return None
        major, minor, patch, prerelease = match.groups()
        return cls(int(major), int(minor), int(patch), prerelease is None)


class UpgradePlan(StrictModel):
    config: ResolvedConfig = Field(description="Config with upgraded refs in place.")
    moved_refs: dict[str, str] = Field(description="New refs by source name.")
    updates: dict[str, LockEntry] = Field(
        description="Updated lock entries by source name."
    )


class SourceUpgrade(StrictModel):
    name: str = Field(description="Source name.")
    previous_ref: str = Field(
        description="Old ref: the locked one, or the config's if unlocked."
    )
    previous: LockEntry | None = Field(description="Old lock entry, if locked.")
    current: LockEntry = Field(description="New lock entry.")


def choose_newest_tag(*, ref: str, current: Version, tags: set[str]) -> str:
    """The newest stable version tag, or `ref` when none is newer."""
    newer = {
        tag: version
        for tag in sorted(tags)
        if (version := Version.parse(tag)) and version.is_stable and version > current
    }
    return max(newer, key=newer.__getitem__, default=ref)


def plan_upgrade(
    *, config: ResolvedConfig, git_sources: dict[str, GitSource], previous: Lock
) -> UpgradePlan:
    sources = config.values.sources.copy()
    moved_refs: dict[str, str] = {}
    updates: dict[str, LockEntry] = {}
    refresh = cache(fetch_clone)
    list_refs = cache(list_ref_names)
    for name, source in sorted(git_sources.items()):
        clone = refresh(source.git)
        tags = list_refs(clone, "refs/tags")
        # git prefers a tag over a branch of the same name.
        if source.ref in list_refs(clone, "refs/heads") - tags:
            updates[name] = pin_source(clone, source)
            continue
        current = Version.parse(source.ref)
        if current is None:
            continue
        newest = choose_newest_tag(ref=source.ref, current=current, tags=tags)
        upgraded = source.model_copy(update={"ref": newest})
        sources[name] = upgraded
        if newest != source.ref:
            moved_refs[name] = newest
        if name not in previous.sources or not previous.sources[name].matches(upgraded):
            updates[name] = pin_source(clone, upgraded)
    return UpgradePlan(
        config=config.model_copy(
            update={"values": config.values.model_copy(update={"sources": sources})}
        ),
        moved_refs=moved_refs,
        updates=updates,
    )


def update_config_refs(*, config: ResolvedConfig, refs: dict[str, str]) -> None:
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(path.read_bytes().decode("utf-8"))
    for name, ref in refs.items():
        document["sources"][name]["ref"] = ref
    write_text_atomically(path=path, text=document.as_string())


def upgrade_sources(
    *, config: ResolvedConfig, names: list[str], dry_run: bool
) -> list[SourceUpgrade]:
    """Move the named git sources to their newest versions; return the changed ones."""
    git_sources = select_git_sources(config, names)
    previous = Lock.read(config.lock_file)
    plan = plan_upgrade(config=config, git_sources=git_sources, previous=previous)
    lock = resolve_lock(config=plan.config, previous=previous, updates=plan.updates)
    upgrades = [
        SourceUpgrade(
            name=name,
            previous_ref=previous.sources.get(name, git_sources[name]).ref,
            previous=previous.sources.get(name),
            current=lock.sources[name],
        )
        for name in sorted(plan.updates)
        if previous.sources.get(name) != lock.sources[name]
    ]
    if dry_run:
        return upgrades
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if plan.moved_refs:
        update_config_refs(config=config, refs=plan.moved_refs)
    if upgrades:
        write_lock(config.lock_file, lock)
    return upgrades
