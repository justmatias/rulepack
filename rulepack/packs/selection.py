import re
from argparse import ArgumentParser, ArgumentTypeError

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
from .sources import Pack, lock_sources


class SourceArgument(GitSource):
    name: str


def parse_source_argument(value: str) -> SourceArgument:
    name, separator, location = value.partition("=")
    git, ref_separator, ref = location.rpartition("@")
    if not (separator and ref_separator and git and ref) or not re.fullmatch(
        r"[A-Za-z0-9_-]+", name
    ):
        raise ArgumentTypeError(
            f"'{value}' must look like <name>=<git url>@<ref>, "
            "with a name of letters, digits, '-' or '_'"
        )
    return SourceArgument(name=name, git=git, ref=ref)


def parse_pack_argument(value: str) -> PackReference:
    try:
        return PackReference.parse(value)
    except ValueError as error:
        raise ArgumentTypeError(str(error)) from error


def add_source_option(parser: ArgumentParser, help_text: str) -> None:
    parser.add_argument(
        "--source",
        type=parse_source_argument,
        action="append",
        default=[],
        metavar="NAME=URL@REF",
        help=help_text,
    )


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
    previous: Lock = Field(description="Lock file contents before resolving sources.")
    lock: Lock = Field(description="Validated lock ready to write or preview.")
    proposed_packs: dict[PackReference, Pack] = Field(
        description="Selected packs validated against the proposed lock."
    )


def plan_source_lock(
    *,
    config: ResolvedConfig,
    update: set[str] | None = None,
    selected_only: bool = False,
) -> PlannedLock:
    """Resolve and validate the proposed lock without writing it."""
    previous = read_lock(config.lock_file)
    lock = lock_sources(
        config=config,
        update=update or set(),
        previous=previous,
        selected_only=selected_only,
    )
    return PlannedLock(
        previous=previous,
        lock=lock,
        proposed_packs=load_proposed_packs(config, lock),
    )


def lock_project_sources(
    *,
    config: ResolvedConfig,
    update: set[str] | None = None,
    selected_only: bool = False,
) -> Lock:
    """Resolve, validate, and write the lock file; return the written lock."""
    planned = plan_source_lock(
        config=config, update=update, selected_only=selected_only
    )
    write_lock(config.lock_file, planned.lock)
    return planned.lock


def add_packs(
    *,
    config: ResolvedConfig,
    references: list[PackReference],
    arguments: list[SourceArgument],
) -> None:
    updated = configure_sources(config, arguments)
    lock = lock_sources(
        config=updated, update=set(), previous=read_lock(config.lock_file)
    )
    missing = list(
        dict.fromkeys(
            reference
            for reference in references
            if reference not in config.values.packs
        )
    )
    updated.values.packs = [*config.values.packs, *missing]
    load_proposed_packs(updated, lock)
    new_sources = updated.values.sources.keys() - config.values.sources.keys()
    write_lock(config.lock_file, lock)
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
