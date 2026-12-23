import logging
from typing import Annotated

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.output import write_json_output, write_output
from rulepack.cli.report import StepJsonOutput, report_results
from rulepack.config import resolve_config
from rulepack.lint import OutputFormat, StepResult
from rulepack.packs import (
    SourceDescription,
    SourceUpgrade,
    describe_sources,
    lock_project_sources,
    read_lock,
    upgrade_sources,
)
from rulepack.verify import check_source_packs

logger = logging.getLogger(__name__)

app = typer.Typer(
    help="Manage pack sources and validate the local pack manifest.",
    rich_markup_mode=None,
    no_args_is_help=True,
)

DryRun = Annotated[
    bool, typer.Option("--dry-run", help="Show commit changes and write nothing.")
]
SourcesJsonOutput = Annotated[
    bool,
    typer.Option(
        "--json", help="Print each source's location, commit and packs as JSON."
    ),
]


def print_sources(described: dict[str, SourceDescription]) -> None:
    for index, (name, source) in enumerate(described.items()):
        if index:
            write_output("\n")
        origin = (
            f"{source.git}@{source.ref} ({source.commit})"
            if source.git
            else source.path
        )
        write_output(f"{name}: {origin}\n")
        width = max((len(pack) for pack in source.packs), default=0) + 1
        for pack, checks in source.packs.items():
            write_output(
                f"  {name}/{pack + ':':<{width}} {', '.join(checks) or '(no checks)'}\n"
            )


def render_pin_heading(change: SourceUpgrade) -> str:
    old_label = change.previous.commit if change.previous else "(unlocked)"
    new_label = change.current.commit
    if change.previous and change.previous.ref != change.current.ref:
        old_label = f"{change.previous.ref} ({old_label})"
        new_label = f"{change.current.ref} ({new_label})"
    return f"{change.name}: {old_label} -> {new_label}"


def print_upgrades(changes: list[SourceUpgrade]) -> None:
    lines = [f"- {render_pin_heading(change)}\n" for change in changes]
    write_output("".join(lines) or "Nothing to upgrade.\n")


@app.command()
def lock() -> None:
    """Pin every git source in rulepack.lock and fetch it."""
    config = resolve_config()
    written = lock_project_sources(config=config)
    logger.info(
        "packs: locked %d source(s) in %s", len(written.sources), config.lock_file
    )


@app.command()
def validate(*, json_output: StepJsonOutput = False) -> None:
    """Validate this repository's packs.toml."""
    config = resolve_config()
    try:
        errors = check_source_packs(config.root)
    except OPERATIONAL_ERRORS as error:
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
    sources: Annotated[list[str] | None, typer.Argument(metavar="SOURCE")] = None,
    dry_run: DryRun = False,
) -> None:
    """Move sources to their newest commits (default: all)."""
    config = resolve_config()
    changes = upgrade_sources(config=config, names=sources or [], dry_run=dry_run)
    if dry_run:
        write_output("Dry run, nothing written:\n")
    print_upgrades(changes)


@app.command(name="list")
def listing(*, json_output: SourcesJsonOutput = False) -> None:
    """List every source's packs and checks."""
    config = resolve_config()
    described = describe_sources(config, read_lock(config.lock_file))
    if json_output:
        payload = {name: source.model_dump() for name, source in described.items()}
        write_json_output(payload, indent=2)
    else:
        print_sources(described)
