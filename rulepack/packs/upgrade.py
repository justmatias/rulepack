import re
from functools import cache
from typing import NamedTuple

from pydantic import Field

from rulepack.config import GitSource, ResolvedConfig, StrictModel

from .edits import edit_config, update_refs
from .fetch import fetch_clone, list_ref_names, read_commit_id
from .lock import Lock, read_lock, write_lock
from .preview import compare_sources
from .selection import plan_source_lock, select_git_sources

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
    pins: dict[str, str] = Field(description="Resolved commit IDs by source name.")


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
    pins: dict[str, str] = {}
    refresh = cache(fetch_clone)
    list_refs = cache(list_ref_names)
    for name, source in sorted(git_sources.items()):
        clone = refresh(source.git)
        tags = list_refs(clone, "refs/tags")
        # git prefers a tag over a branch of the same name.
        if source.ref in list_refs(clone, "refs/heads") - tags:
            pins[name] = read_commit_id(clone, source.ref)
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
            pins[name] = read_commit_id(clone, newest)
    return UpgradePlan(
        config=config.model_copy(
            update={"values": config.values.model_copy(update={"sources": sources})}
        ),
        moved_refs=moved_refs,
        pins=pins,
    )


def render_upgrade(lines: list[str]) -> str:
    if not lines:
        return "Nothing to upgrade.\n"
    return "".join(re.sub(r"^( *)", r"\1- ", line) + "\n" for line in lines)


def upgrade_sources(*, config: ResolvedConfig, names: list[str], dry_run: bool) -> str:
    """Move the named git sources to their newest versions; return the rule changes."""
    git_sources = select_git_sources(config, names)
    previous = read_lock(config.lock_file)
    plan = plan_upgrade(config=config, git_sources=git_sources, previous=previous)
    sources = set(plan.pins)
    planned = plan_source_lock(
        config=plan.config,
        update=sources,
        selected_only=True,
        previous=previous,
        pins=plan.pins,
    )
    changed = {
        name
        for name in sources
        if planned.previous.sources.get(name) != planned.lock.sources[name]
    }
    lines = compare_sources(
        config=plan.config,
        sources=changed,
        previous=planned.previous,
        proposed=planned.lock,
        proposed_packs=planned.proposed_packs,
    )
    rendered = render_upgrade(lines)
    if dry_run:
        return rendered
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if plan.moved_refs:
        edit_config(config, lambda document: update_refs(document, plan.moved_refs))
    if sources:
        write_lock(config.lock_file, planned.lock)
    return rendered
