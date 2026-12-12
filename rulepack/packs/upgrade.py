import re
from typing import NamedTuple

import tomlkit

from rulepack.config import CONFIG_FILE_NAME, GitSource, ResolvedConfig, StrictModel
from rulepack.utils import write_text_atomically

from .fetch import fetch_clone, list_ref_names
from .lock import Lock, read_lock, write_lock
from .preview import render_source_changes
from .selection import validate_pack_selection
from .sources import group_selected_packs, lock_sources

VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class Version(NamedTuple):
    major: int
    minor: int
    patch: int
    # Last, so a prerelease sorts below its stable version.
    is_stable: bool


class UpgradePlan(StrictModel):
    # The config with every upgraded ref in place.
    config: ResolvedConfig
    # The new ref of each source whose ref moves.
    moved_refs: dict[str, str]
    # The sources whose pins must be resolved again.
    sources: set[str]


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
    to_resolve: set[str] = set()
    for name, source in sorted(git_sources.items()):
        clone = fetch_clone(source.git)
        tags = list_ref_names(clone, "refs/tags")
        # git prefers a tag over a branch of the same name.
        if source.ref in list_ref_names(clone, "refs/heads") - tags:
            to_resolve.add(name)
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
            to_resolve.add(name)
    values = config.values.model_copy(update={"sources": sources})
    return UpgradePlan(
        config=config.model_copy(update={"values": values}),
        moved_refs=moved_refs,
        sources=to_resolve,
    )


def render_upgrade(*, plan: UpgradePlan, previous: Lock, proposed: Lock) -> str:
    """The changed sources as a Markdown list, ready for a PR description."""
    selected = group_selected_packs(plan.config)
    lines = [
        line
        for name in sorted(plan.sources)
        if previous.sources.get(name) != proposed.sources[name]
        for line in render_source_changes(
            source=name,
            references=selected.get(name, []),
            old_entry=previous.sources.get(name),
            new_entry=proposed.sources[name],
        )
    ]
    if not lines:
        return "Nothing to upgrade.\n"
    return "".join(re.sub(r"^( *)", r"\1- ", line) + "\n" for line in lines)


def write_source_refs(config: ResolvedConfig, refs: dict[str, str]) -> None:
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(path.read_bytes().decode("utf-8"))
    for name, ref in refs.items():
        document["sources"][name]["ref"] = ref
    write_text_atomically(path=path, text=document.as_string())


def upgrade_sources(
    *, config: ResolvedConfig, git_sources: dict[str, GitSource], dry_run: bool
) -> str:
    """Move the named git sources to their newest versions; return the rule changes."""
    previous = read_lock(config.lock_file)
    plan = plan_upgrade(config=config, git_sources=git_sources, previous=previous)
    proposed = lock_sources(
        config=plan.config, update=plan.sources, previous=previous, selected_only=True
    )
    rendered = render_upgrade(plan=plan, previous=previous, proposed=proposed)
    if dry_run:
        return rendered
    references = [
        reference
        for reference in config.values.packs
        if reference.source in plan.sources
    ]
    validate_pack_selection(config=plan.config, references=references, lock=proposed)
    # Config first: after a crash, a rerun sees the old lock and reports every change.
    if plan.moved_refs:
        write_source_refs(config, plan.moved_refs)
    if plan.sources:
        write_lock(config.lock_file, proposed)
    return rendered
