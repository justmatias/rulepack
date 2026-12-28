import logging
from typing import Annotated

import typer

from rulepack.cli.output import write_json_output, write_output
from rulepack.cli.report import StepJsonOutput, log_step_messages, report_results
from rulepack.config import resolve_config
from rulepack.errors import OPERATIONAL_ERRORS
from rulepack.lint import StepResult
from rulepack.packs import (
    GitSourceDescription,
    Lock,
    LockEntry,
    SourceDescription,
    SourceUpgrade,
    describe_sources,
    lock_project_sources,
    upgrade_sources,
)
from rulepack.verify import check_source_packs

logger = logging.getLogger(__name__)

app = typer.Typer(
    help="Manage pack sources and validate the local pack manifest.",
    rich_markup_mode=None,
    no_args_is_help=True,
)

SourceNames = Annotated[list[str] | None, typer.Argument(metavar="SOURCE")]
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
        match source:
            case GitSourceDescription():
                origin = f"{source.git}@{source.ref} ({source.commit})"
            case _:
                origin = source.path
        write_output(f"{name}: {origin}\n")
        width = max((len(pack) for pack in source.packs), default=0) + 1
        for pack, checks in source.packs.items():
            write_output(
                f"  {name}/{pack + ':':<{width}} {', '.join(checks) or '(no checks)'}\n"
            )


def render_pin_heading(change: SourceUpgrade) -> str:
    match change.previous:
        case LockEntry(commit=commit):
            old_label = old_commit = commit
        case _:
            old_label, old_commit = "(unlocked)", "unlocked"
    new_label = change.current.commit
    if change.previous.ref != change.current.ref:
        old_label = f"{change.previous.ref} ({old_commit})"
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
        result = check_source_packs(config.root)
    except OPERATIONAL_ERRORS as error:
        result = StepResult(ok=False, messages=[str(error)])
    log_step_messages(result)
    report_results(
        command="packs validate",
        results={"packs": result},
        json_output=json_output,
    )
    if not result.ok:
        raise typer.Exit(1)


@app.command()
def upgrade(
    *,
    sources: SourceNames = None,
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
    described = describe_sources(config, Lock.read(config.lock_file))
    if json_output:
        # Both kinds of source keep every key, in this order, with `packs` last.
        nulls = {"git": None, "ref": None, "path": None, "commit": None}
        payload = {
            name: nulls | source.model_dump(mode="json")
            for name, source in described.items()
        }
        write_json_output(payload, indent=2)
    else:
        print_sources(described)
