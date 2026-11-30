import re
from argparse import ArgumentParser, ArgumentTypeError
from pathlib import Path

import tomlkit

from rulepack.config import CONFIG_FILE_NAME, ConfigError, GitSource, ResolvedConfig
from rulepack.packs.lock import Lock, read_lock, write_lock, write_text_atomically
from rulepack.packs.manifest import load_manifest
from rulepack.packs.sources import group_selected_packs, lock_sources, resolve_source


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
    config: ResolvedConfig, names: list[str], lock: Lock
) -> None:
    selected = config.model_copy(
        update={"values": config.values.model_copy(update={"packs": names})}
    )
    grouped = group_selected_packs(selected)
    for source, packs in grouped.items():
        resolved = resolve_source(source, config.values.sources[source], lock)
        manifest = load_manifest(resolved.root)
        for pack in packs:
            if pack not in manifest.packs:
                raise ConfigError(f"source {source!r} has no pack {pack!r}")


def add_packs(
    config: ResolvedConfig, names: list[str], arguments: list[SourceArgument]
) -> None:
    updated = configure_sources(config, arguments)
    lock = lock_sources(updated, set())
    validate_pack_selection(updated, names, lock)
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(
        path.read_bytes().decode("utf-8") if path.is_file() else ""
    )
    missing = list(
        dict.fromkeys(name for name in names if name not in config.values.packs)
    )
    new_sources = updated.values.sources.keys() - config.values.sources.keys()
    if new_sources:
        sources = document.setdefault("sources", tomlkit.table())
        for name in sorted(new_sources):
            entry = tomlkit.inline_table()
            entry.update(updated.values.sources[name].model_dump())
            sources[name] = entry
    if missing:
        document.setdefault("packs", tomlkit.array()).extend(missing)

    write_lock(config.lock_file, lock)
    write_text_atomically(path, document.as_string())


def remove_packs(config: ResolvedConfig, names: list[str]) -> None:
    for selected in names:
        _, separator, name = selected.partition("/")
        if not separator or not name or "/" in name:
            raise ConfigError(f"pack {selected!r}: select packs as '<source>/<pack>'")

    removed = set(names).intersection(config.values.packs)
    configured = config.values.sources
    remaining = set(config.values.packs) - removed
    remaining_sources = {pack.partition("/")[0] for pack in remaining}
    unused = {pack.partition("/")[0] for pack in removed} - remaining_sources
    requested = {pack.partition("/")[0] for pack in names}
    lock = read_lock(config.lock_file)
    stale_pins = lock.sources.keys() & (unused | (requested - configured.keys()))

    if removed and config.file is not None:
        write_pack_removal(config.file, removed, unused.intersection(configured))

    if stale_pins:
        for name in stale_pins:
            del lock.sources[name]
        write_lock(config.lock_file, lock)


def write_pack_removal(path: Path, removed: set[str], unused: set[str]) -> None:
    document = tomlkit.parse(path.read_bytes().decode("utf-8"))
    packs = document["packs"]
    for index in reversed(range(len(packs))):
        if packs[index] in removed:
            del packs[index]
    for name in unused:
        del document["sources"][name]
    write_text_atomically(path, document.as_string())
