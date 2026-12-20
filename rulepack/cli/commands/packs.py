import json
import logging
import sys
from pathlib import Path
from typing import Annotated

import typer

from rulepack.cli.report import report_results
from rulepack.config import ConfigError, PackReference, resolve_config
from rulepack.lint import OutputFormat, StepResult
from rulepack.packs import (
    SourceArgument,
    SourceDescription,
    add_packs,
    describe_configured_sources,
    describe_sources,
    lock_project_sources,
    read_lock,
    remove_packs,
    upgrade_sources,
)
from rulepack.verify import check_source_packs

logger = logging.getLogger(__name__)

app = typer.Typer(add_completion=False, rich_markup_mode=None, no_args_is_help=True)

JsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]
DryRun = Annotated[
    bool, typer.Option("--dry-run", help="Show rule changes and write nothing.")
]
SourceOption = Annotated[
    list[str] | None,
    typer.Option(
        "--source",
        metavar="NAME=URL@REF",
        help="Declare a source, or list its packs when no pack is given.",
    ),
]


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


def parse_pack_argument(value: str) -> PackReference:
    """`SOURCE/PACK`: reuse the pack reference's Pydantic validation."""
    try:
        return PackReference.parse(value)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error


def parse_source_argument(value: str) -> SourceArgument:
    """`NAME=URL@REF`: reuse the source argument's Pydantic validation."""
    try:
        return SourceArgument.parse(value)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error


@app.command()
def lock(*, ctx: typer.Context) -> None:
    """Pin every git source in rulepack.lock and fetch it."""
    config = resolve_config(start=ctx.obj)
    written = lock_project_sources(config=config)
    logger.info(
        "packs: locked %d source(s) in %s", len(written.sources), config.lock_file
    )


@app.command()
def validate(*, ctx: typer.Context, json_output: JsonOutput = False) -> None:
    """Validate this repository's packs.toml."""
    config = resolve_config(start=ctx.obj)
    try:
        errors = check_source_packs(config.root)
    except ConfigError as error:
        errors = [str(error)]
    for message in errors:
        logger.error("%s", message)
    result = StepResult(ok=not errors, messages=errors)
    report_results(
        command="packs validate",
        results={"packs": result},
        output=OutputFormat.JSON if json_output else OutputFormat.TEXT,
    )
    if errors:
        raise typer.Exit(1)


@app.command()
def upgrade(
    *,
    ctx: typer.Context,
    sources: Annotated[list[str] | None, typer.Argument(metavar="SOURCE")] = None,
    dry_run: DryRun = False,
) -> None:
    """Move sources to their newest version (default: all)."""
    config = resolve_config(start=ctx.obj)
    sys.stdout.write(
        upgrade_sources(config=config, names=sources or [], dry_run=dry_run)
    )


@app.command(name="list")
def listing(*, ctx: typer.Context, json_output: JsonOutput = False) -> None:
    """List every source's packs and checks."""
    config = resolve_config(start=ctx.obj)
    described = describe_sources(config, read_lock(config.lock_file))
    if json_output:
        payload = {name: source.model_dump() for name, source in described.items()}
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        print_sources(described)


@app.command()
def add(
    *,
    ctx: typer.Context,
    packs: Annotated[list[str] | None, typer.Argument(metavar="SOURCE/PACK")] = None,
    source: SourceOption = None,
) -> None:
    """Select packs and lock their sources."""
    references = [parse_pack_argument(value) for value in packs or []]
    arguments = [parse_source_argument(value) for value in source or []]
    if not (references or arguments):
        raise typer.BadParameter("specify at least one pack or --source")
    config = resolve_config(start=ctx.obj)
    if references:
        add_packs(config=config, references=references, arguments=arguments)
    else:
        print_sources(describe_configured_sources(config, arguments))


@app.command()
def remove(
    *,
    ctx: typer.Context,
    packs: Annotated[list[str], typer.Argument(metavar="SOURCE/PACK")],
) -> None:
    """Deselect packs and drop unused sources."""
    references = [parse_pack_argument(value) for value in packs]
    remove_packs(resolve_config(start=ctx.obj), references)


def main(argv: list[str] | None = None, *, start: Path | None = None) -> int:
    """`rulepack packs`: manage pack sources and validate the local pack manifest."""
    exit_code = 0
    try:
        app(args=argv, prog_name="rulepack packs", standalone_mode=True, obj=start)
    except SystemExit as error:
        exit_code = int(error.code or 0)
    return exit_code
