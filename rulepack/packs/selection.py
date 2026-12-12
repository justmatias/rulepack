import re
from argparse import ArgumentParser, ArgumentTypeError
from pathlib import Path

import tomlkit

from rulepack.config import (
    CONFIG_FILE_NAME,
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
)
from rulepack.utils import write_text_atomically

from .lock import Lock, read_lock, write_lock
from .sources import (
    build_pack,
    expand_pack_references,
    group_selected_packs,
    load_source_catalog,
    lock_sources,
    resolve_source,
)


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


def validate_pack_selection(
    *, config: ResolvedConfig, references: list[PackReference], lock: Lock
) -> None:
    selected = config.model_copy(
        update={"values": config.values.model_copy(update={"packs": references})}
    )
    grouped = group_selected_packs(selected)
    for source, packs in grouped.items():
        resolved = resolve_source(
            name=source, source=config.values.sources[source], lock=lock
        )
        catalog = load_source_catalog(resolved.root)
        # Build every selected pack, as `lint` does: a pack that lists a check
        # the source does not define, or one it lists twice, is refused here
        # rather than by the next `lint`.
        for reference in expand_pack_references(packs, catalog.manifest):
            build_pack(reference=reference, catalog=catalog, commit=resolved.commit)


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
    validate_pack_selection(config=updated, references=references, lock=lock)
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(
        path.read_bytes().decode("utf-8") if path.is_file() else ""
    )
    missing = list(
        dict.fromkeys(
            reference
            for reference in references
            if reference not in config.values.packs
        )
    )
    new_sources = updated.values.sources.keys() - config.values.sources.keys()
    if new_sources:
        sources = document.setdefault("sources", tomlkit.table())
        for name in sorted(new_sources):
            entry = tomlkit.inline_table()
            entry.update(updated.values.sources[name].model_dump())
            sources[name] = entry
    if missing:
        document.setdefault("packs", tomlkit.array()).extend([
            reference.qualified for reference in missing
        ])

    write_lock(config.lock_file, lock)
    write_text_atomically(path=path, text=document.as_string())


def remove_packs(config: ResolvedConfig, references: list[PackReference]) -> None:
    requested = {reference.source for reference in references}

    removed = set(references).intersection(config.values.packs)
    configured = config.values.sources
    remaining = set(config.values.packs) - removed
    remaining_sources = {reference.source for reference in remaining}
    unused = {reference.source for reference in removed} - remaining_sources
    lock = read_lock(config.lock_file)
    stale_pins = lock.sources.keys() & (unused | (requested - configured.keys()))

    if removed and config.file is not None:
        write_pack_removal(
            path=config.file,
            removed=removed,
            unused=unused.intersection(configured),
        )

    if stale_pins:
        write_lock(config.lock_file, lock.without(stale_pins))


def write_pack_removal(
    *, path: Path, removed: set[PackReference], unused: set[str]
) -> None:
    document = tomlkit.parse(path.read_bytes().decode("utf-8"))
    packs = document["packs"]
    qualified = {reference.qualified for reference in removed}
    for index in reversed(range(len(packs))):
        if packs[index] in qualified:
            del packs[index]
    for name in unused:
        del document["sources"][name]
    write_text_atomically(path=path, text=document.as_string())
