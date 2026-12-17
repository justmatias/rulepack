from rulepack.config import (
    PackReference,
    ResolvedConfig,
)

from .edits import add_selection, edit_config, remove_selection
from .loading import load_proposed_packs
from .planning import plan_source_lock
from .sources import SourceArgument, configure_sources, read_lock, write_lock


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
