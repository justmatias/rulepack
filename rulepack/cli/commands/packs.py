import argparse
import json
import logging
import sys
from pathlib import Path

from rulepack.cli.options import (
    add_output_flags,
    add_source_option,
    parse_pack_argument,
)
from rulepack.cli.report import report_results
from rulepack.config import ConfigError, ResolvedConfig, resolve_config
from rulepack.lint import OutputFormat, StepResult
from rulepack.packs import (
    SourceDescription,
    add_packs,
    describe_configured_sources,
    describe_sources,
    lock_project_sources,
    preview_source_updates,
    read_lock,
    remove_packs,
    update_project_sources,
    upgrade_sources,
)
from rulepack.verify import check_source_packs

logger = logging.getLogger(__name__)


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


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack packs",
        description="Manage pack sources and validate the local pack manifest.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "lock", help="Pin every git source in rulepack.lock and fetch it."
    )
    validate = commands.add_parser(
        "validate", help="Validate this repository's packs.toml."
    )
    add_output_flags(validate, OutputFormat.JSON)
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


def validate_packs(config: ResolvedConfig, output: OutputFormat) -> int:
    try:
        errors = check_source_packs(
            config.root, require_examples=config.values.source_lint.require_examples
        )
    except ConfigError as error:
        errors = [str(error)]
    for message in errors:
        logger.error("%s", message)
    result = StepResult(ok=not errors, messages=errors)
    report_results(command="packs validate", results={"packs": result}, output=output)
    return int(bool(errors))


def pin_sources(config: ResolvedConfig, arguments: argparse.Namespace) -> None:
    is_update = arguments.command == "update"
    if is_update and arguments.dry_run:
        sys.stdout.write(preview_source_updates(config=config, names=arguments.sources))
        return
    lock = (
        update_project_sources(config=config, names=arguments.sources)
        if is_update
        else lock_project_sources(config=config)
    )
    logger.info("packs: locked %d source(s) in %s", len(lock.sources), config.lock_file)


def main(argv: list[str] | None = None, *, start: Path | None = None) -> int:
    arguments = parse_arguments(argv)
    config = resolve_config(start=start)
    if arguments.command == "validate":
        return validate_packs(config, arguments.output)
    if arguments.command == "add":
        if arguments.packs:
            add_packs(
                config=config, references=arguments.packs, arguments=arguments.source
            )
        else:
            print_sources(describe_configured_sources(config, arguments.source))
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
        sys.stdout.write(
            upgrade_sources(
                config=config, names=arguments.sources, dry_run=arguments.dry_run
            )
        )
        return 0
    pin_sources(config, arguments)
    return 0
