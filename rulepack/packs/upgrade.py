import re
from functools import cache
from typing import NamedTuple

import tomlkit
from pydantic import Field

from rulepack.config import CONFIG_FILE_NAME, GitSource, ResolvedConfig, StrictModel
from rulepack.utils import write_text_atomically

from .planning import resolve_lock, select_git_sources
from .sources import (
    Lock,
    LockEntry,
    fetch_clone,
    list_ref_names,
    read_commit_id,
    read_lock,
    write_lock,
)

VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class Version(NamedTuple):
    major: int
    minor: int
    patch: int
    # Last, so a prerelease sorts below its stable version.
    is_stable: bool


class UpgradePlan(StrictModel):
    config: ResolvedConfig = Field(description="Config with upgraded refs in place.")
    moved_refs: dict[str, str] = Field(description="New refs by source name.")
    updates: dict[str, LockEntry] = Field(
        description="Updated lock entries by source name."
    )


def parse_version(tag: str) -> Version | None:
    match = VERSION_PATTERN.fullmatch(tag)
    if match is None:
        return None
    major, minor, patch, prerelease = match.groups()
    return Version(int(major), int(minor), int(patch), prerelease is None)


def choose_newest_tag(*, ref: str, current: Version, tags: set[str]) -> str:
    """The newest stable version tag, or `ref` when none is newer."""
    newer = {
        tag: version
        for tag in sorted(tags)
        if (version := parse_version(tag)) and version.is_stable and version > current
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
            updates[name] = LockEntry(
                git=source.git,
                ref=source.ref,
                commit=read_commit_id(clone, source.ref),
            )
            continue
        current = parse_version(source.ref)
        if current is None:
            continue
        newest = choose_newest_tag(ref=source.ref, current=current, tags=tags)
        upgraded = source.model_copy(update={"ref": newest})
        sources[name] = upgraded
        if newest != source.ref:
            moved_refs[name] = newest
        if name not in previous.sources or not previous.sources[name].matches(upgraded):
            updates[name] = LockEntry(
                git=upgraded.git,
                ref=upgraded.ref,
                commit=read_commit_id(clone, newest),
            )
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


def render_pin_heading(
    *, source: str, old_entry: LockEntry | None, new_entry: LockEntry
) -> str:
    old_label = old_entry.commit if old_entry else "(unlocked)"
    new_label = new_entry.commit
    if old_entry and old_entry.ref != new_entry.ref:
        old_label = f"{old_entry.ref} ({old_label})"
        new_label = f"{new_entry.ref} ({new_label})"
    return f"{source}: {old_label} -> {new_label}"


def upgrade_sources(*, config: ResolvedConfig, names: list[str], dry_run: bool) -> str:
    """Move the named git sources to their newest versions; return the changes."""
    git_sources = select_git_sources(config, names)
    previous = read_lock(config.lock_file)
    plan = plan_upgrade(config=config, git_sources=git_sources, previous=previous)
    lock = resolve_lock(config=plan.config, previous=previous, updates=plan.updates)
    changed = [
        name
        for name in sorted(plan.updates)
        if previous.sources.get(name) != lock.sources[name]
    ]
    lines = [
        f"- {
            render_pin_heading(
                source=source,
                old_entry=previous.sources.get(source),
                new_entry=lock.sources[source],
            )
        }\n"
        for source in changed
    ]
    rendered = "".join(lines) if lines else "Nothing to upgrade.\n"
    if dry_run:
        return rendered
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if plan.moved_refs:
        update_config_refs(config=config, refs=plan.moved_refs)
    if changed:
        write_lock(config.lock_file, lock)
    return rendered
