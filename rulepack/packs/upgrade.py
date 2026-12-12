import re
from functools import cache
from typing import NamedTuple

from pydantic import Field

from rulepack.config import GitSource, PackReference, ResolvedConfig, StrictModel

from .checks import load_proposed_packs
from .edits import edit_config, update_refs
from .fetch import fetch_clone, list_ref_names, read_commit_id
from .lock import Lock, read_lock, write_lock
from .preview import render_source_changes
from .sources import Pack, group_selected_packs, lock_sources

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
    for name, source in sorted(git_sources.items()):
        clone = refresh(source.git)
        tags = list_ref_names(clone, "refs/tags")
        # git prefers a tag over a branch of the same name.
        if source.ref in list_ref_names(clone, "refs/heads") - tags:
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
        entry = previous.sources.get(name)
        if entry is None or not entry.matches(upgraded):
            pins[name] = read_commit_id(clone, newest)
    return UpgradePlan(
        config=config.model_copy(
            update={"values": config.values.model_copy(update={"sources": sources})}
        ),
        moved_refs=moved_refs,
        pins=pins,
    )


def render_upgrade(
    *,
    plan: UpgradePlan,
    previous: Lock,
    proposed: Lock,
    proposed_packs: dict[PackReference, Pack],
) -> str:
    """The changed sources as a Markdown list, ready for a PR description."""
    selected = group_selected_packs(plan.config)
    lines = [
        line
        for name in sorted(plan.pins)
        if previous.sources.get(name) != proposed.sources[name]
        for line in render_source_changes(
            source=name,
            references=selected.get(name, []),
            old_entry=previous.sources.get(name),
            new_entry=proposed.sources[name],
            proposed=proposed_packs,
        )
    ]
    if not lines:
        return "Nothing to upgrade.\n"
    return "".join(re.sub(r"^( *)", r"\1- ", line) + "\n" for line in lines)


def upgrade_sources(
    *, config: ResolvedConfig, git_sources: dict[str, GitSource], dry_run: bool
) -> str:
    """Move the named git sources to their newest versions; return the rule changes."""
    previous = read_lock(config.lock_file)
    plan = plan_upgrade(config=config, git_sources=git_sources, previous=previous)
    sources = set(plan.pins)
    proposed = lock_sources(
        config=plan.config,
        update=sources,
        previous=previous,
        selected_only=True,
        pins=plan.pins,
    )
    proposed_packs = load_proposed_packs(plan.config, proposed)
    rendered = render_upgrade(
        plan=plan, previous=previous, proposed=proposed, proposed_packs=proposed_packs
    )
    if dry_run:
        return rendered
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if plan.moved_refs:
        edit_config(config, lambda document: update_refs(document, plan.moved_refs))
    if sources:
        write_lock(config.lock_file, proposed)
    return rendered
