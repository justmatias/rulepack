from pydantic import Field

from rulepack.config import (
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
    StrictModel,
)

from .checks import load_proposed_packs
from .edits import add_selection, edit_config, remove_selection
from .lock import Lock, read_lock, write_lock
from .manifest import load_manifest
from .preview import render_update_preview
from .sources import Pack, lock_sources, resolve_source


class SourceArgument(GitSource):
    name: str


class SourceDescription(StrictModel):
    git: str | None = None
    ref: str | None = None
    path: str | None = None
    commit: str | None
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )


def describe_sources(
    config: ResolvedConfig, lock: Lock
) -> dict[str, SourceDescription]:
    described: dict[str, SourceDescription] = {}
    for name, source in sorted(config.values.sources.items()):
        resolved = resolve_source(name=name, source=source, lock=lock)
        manifest = load_manifest(resolved.root)
        described[name] = SourceDescription(
            **source.model_dump(mode="json"),
            commit=resolved.commit,
            packs={
                pack: list(manifest.packs[pack].checks)
                for pack in sorted(manifest.packs)
            },
        )
    return described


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


def configure_sources(
    config: ResolvedConfig, arguments: list[SourceArgument]
) -> ResolvedConfig:
    sources = config.values.sources.copy()
    for argument in arguments:
        source = GitSource(git=argument.git, ref=argument.ref)
        existing = sources.setdefault(argument.name, source)
        if existing != source:
            raise ConfigError(
                f"source {argument.name!r} is already configured differently"
            )
    return config.model_copy(
        update={"values": config.values.model_copy(update={"sources": sources})}
    )


class PlannedLock(StrictModel):
    updated: set[str] = Field(description="Git sources re-resolved to their ref.")
    previous: Lock = Field(description="Lock file contents before resolving sources.")
    lock: Lock = Field(description="Validated lock ready to write or preview.")
    proposed_packs: dict[PackReference, Pack] = Field(
        description="Selected packs validated against the proposed lock."
    )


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


def preview_source_updates(*, config: ResolvedConfig, names: list[str]) -> str:
    """Preview pin and rule changes for the named git sources without writing."""
    planned = plan_source_updates(config=config, names=names)
    return render_update_preview(
        config=config,
        sources=planned.updated,
        previous=planned.previous,
        proposed=planned.lock,
        proposed_packs=planned.proposed_packs,
    )


def add_packs(
    *,
    config: ResolvedConfig,
    references: list[PackReference],
    arguments: list[SourceArgument],
) -> None:
    updated = configure_sources(config, arguments)
    missing = list(
        dict.fromkeys(
            reference
            for reference in references
            if reference not in config.values.packs
        )
    )
    updated.values.packs = [*config.values.packs, *missing]
    planned = plan_source_lock(config=updated, update=set(), selected_only=False)
    new_sources = updated.values.sources.keys() - config.values.sources.keys()
    write_lock(config.lock_file, planned.lock)
    edit_config(
        config,
        lambda document: add_selection(
            document=document,
            missing=missing,
            sources={name: updated.values.sources[name] for name in new_sources},
        ),
    )


def remove_packs(config: ResolvedConfig, references: list[PackReference]) -> None:
    requested = {reference.source for reference in references}

    removed = set(references).intersection(config.values.packs)
    configured = config.values.sources
    remaining = [pack for pack in config.values.packs if pack not in removed]
    remaining_sources = {reference.source for reference in remaining}
    unused = {reference.source for reference in removed} - remaining_sources
    lock = read_lock(config.lock_file)
    stale_pins = lock.sources.keys() & (unused | (requested - configured.keys()))

    if removed and config.file is not None:
        values = config.values.model_copy(update={"packs": remaining})
        load_proposed_packs(config.model_copy(update={"values": values}), lock)
        edit_config(
            config,
            lambda document: remove_selection(
                document=document,
                removed=removed,
                unused=unused.intersection(configured),
            ),
        )

    if stale_pins:
        write_lock(config.lock_file, lock.without(stale_pins))
