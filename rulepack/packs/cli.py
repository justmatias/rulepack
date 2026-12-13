import argparse
import json
import logging
import sys
from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ConfigError,
    GitSource,
    ResolvedConfig,
    StrictModel,
    resolve_config,
)

from .checks import load_proposed_packs
from .lock import Lock, read_lock, write_lock
from .manifest import load_manifest
from .preview import render_update_preview
from .selection import (
    add_packs,
    add_source_option,
    configure_sources,
    parse_pack_argument,
    remove_packs,
)
from .sources import lock_sources, resolve_source
from .upgrade import upgrade_sources

logger = logging.getLogger(__name__)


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


def print_sources(described: dict[str, SourceDescription]) -> None:
    for name, source in described.items():
        origin = (
            f"{source.git}@{source.ref} ({source.commit})"
            if source.git
            else source.path
        )
        sys.stdout.write(f"{name}: {origin}\n")
        for pack, checks in source.packs.items():
            sys.stdout.write(f"  {name}/{pack}: {', '.join(checks) or '(no checks)'}\n")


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


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack packs",
        description="Pin, update, upgrade and list the pack sources in .rulepack.toml.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "lock", help="Pin every git source in rulepack.lock and fetch it."
    )
    update = commands.add_parser(
        "update", help="Re-resolve the refs of these sources (default: all)."
    )
    update.add_argument("sources", nargs="*", metavar="SOURCE")
    update.add_argument(
        "--dry-run", action="store_true", help="Preview pin and selected rule changes."
    )
    upgrade = commands.add_parser(
        "upgrade", help="Move sources to their newest version (default: all)."
    )
    upgrade.add_argument("sources", nargs="*", metavar="SOURCE")
    upgrade.add_argument(
        "--dry-run", action="store_true", help="Show rule changes and write nothing."
    )
    listing = commands.add_parser("list", help="List every source's packs and checks.")
    listing.add_argument("--json", action="store_true")
    add = commands.add_parser("add", help="Select packs and lock their sources.")
    add.add_argument(
        "packs", nargs="*", type=parse_pack_argument, metavar="SOURCE/PACK"
    )
    add_source_option(add, "Declare a source, or list its packs when no pack is given.")
    remove = commands.add_parser(
        "remove", help="Deselect packs and drop unused sources."
    )
    remove.add_argument(
        "packs", nargs="+", type=parse_pack_argument, metavar="SOURCE/PACK"
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "add" and not (arguments.packs or arguments.source):
        add.error("specify at least one pack or --source")
    return arguments


def main(argv: list[str] | None = None, *, start: Path | None = None) -> int:
    arguments = parse_arguments(argv)
    config = resolve_config(start=start)
    if arguments.command == "add":
        if arguments.packs:
            add_packs(
                config=config, references=arguments.packs, arguments=arguments.source
            )
        else:
            configured = configure_sources(config, arguments.source)
            configured.values.sources = {
                source.name: configured.values.sources[source.name]
                for source in arguments.source
            }
            lock = lock_sources(
                config=configured,
                update=set(),
                previous=read_lock(config.lock_file),
            )
            print_sources(describe_sources(configured, lock))
        return 0
    if arguments.command == "remove":
        remove_packs(config, arguments.packs)
        return 0
    if arguments.command == "list":
        described = describe_sources(config, read_lock(config.lock_file))
        if arguments.json:
            payload = {name: source.model_dump() for name, source in described.items()}
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            print_sources(described)
        return 0
    if arguments.command == "upgrade":
        selected = select_git_sources(config, arguments.sources)
        sys.stdout.write(
            upgrade_sources(
                config=config, git_sources=selected, dry_run=arguments.dry_run
            )
        )
        return 0
    if arguments.command == "lock":
        lock = lock_sources(
            config=config, update=set(), previous=read_lock(config.lock_file)
        )
    else:
        update = set(select_git_sources(config, arguments.sources))
        previous = read_lock(config.lock_file)
        lock = lock_sources(
            config=config,
            update=update,
            previous=previous,
            selected_only=bool(arguments.sources),
        )
        if arguments.dry_run:
            sys.stdout.write(
                render_update_preview(
                    config=config, sources=update, previous=previous, proposed=lock
                )
            )
            return 0
    load_proposed_packs(config, lock)
    write_lock(config.lock_file, lock)
    logger.info("packs: locked %d source(s) in %s", len(lock.sources), config.lock_file)
    return 0
