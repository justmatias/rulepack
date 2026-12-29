import logging
from typing import Annotated

import typer

from rulepack.core.errors import OPERATIONAL_ERRORS
from rulepack.core.models.lint import StepFailedError
from rulepack.core.models.packs import SourceDescription, SourceUpgrade
from rulepack.core.packs import SourceLocker, describe_sources
from rulepack.core.ports import (
    PackPorts,
    ProjectStore,
    RuleEngine,
    SourceCatalogStore,
)
from rulepack.core.verify import check_source_packs
from rulepack.injections import build_container

# Intra-package imports within adapters/cli (absolute imports are deep imports).
# ast-grep-ignore: no-parent-relative-import
from ..output import write_json_output, write_output

# ast-grep-ignore: no-parent-relative-import
from ..report import StepJsonOutput, log_step_messages, report_results

logger = logging.getLogger(__name__)

app = typer.Typer(
    help="Manage pack sources and validate the local pack manifest.",
    rich_markup_mode=None,
    no_args_is_help=True,
)

SourceNames = Annotated[list[str] | None, typer.Argument(metavar="SOURCE")]
DryRun = Annotated[
    bool,
    typer.Option("--dry-run", help="Show ref and commit changes and write nothing."),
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
        write_output(f"{name}: {source.location}\n")
        width = max((len(pack) for pack in source.packs), default=0) + 1
        for pack, checks in source.packs.items():
            write_output(
                f"  {name}/{pack + ':':<{width}} {', '.join(checks) or '(no checks)'}\n"
            )


def render_pin_heading(change: SourceUpgrade) -> str:
    if change.previous == change.current:
        return (
            f"{change.name}: {change.previous_config_ref} -> {change.current.ref} "
            f"(lock unchanged at {change.current.commit})"
        )
    commit = change.previous.pinned_commit
    old_label, old_commit = commit or "(unlocked)", commit or "unlocked"
    new_label = change.current.commit
    if change.previous.ref != change.current.ref:
        old_label = f"{change.previous.ref} ({old_commit})"
        new_label = f"{change.current.ref} ({new_label})"
    heading = f"{change.name}: {old_label} -> {new_label}"
    if (
        change.previous_config_ref is not None
        and change.previous_config_ref != change.previous.ref
    ):
        heading += f" (config: {change.previous_config_ref} -> {change.current.ref})"
    return heading


def print_upgrades(changes: list[SourceUpgrade]) -> None:
    lines = [f"- {render_pin_heading(change)}\n" for change in changes]
    write_output("".join(lines) or "Nothing to upgrade.\n")


def build_locker() -> SourceLocker:
    container = build_container()
    return SourceLocker(
        config=container.get(ProjectStore).resolve_config(),
        ports=container.get(PackPorts),
    )


@app.command()
def lock() -> None:
    """Pin every git source in rulepack.lock and fetch it."""
    locker = build_locker()
    written = locker.lock()
    logger.info(
        "packs: locked %d source(s) in %s",
        len(written.sources),
        locker.config.lock_file,
    )


@app.command()
def validate(*, json_output: StepJsonOutput = False) -> None:
    """Validate this repository's packs.toml."""
    container = build_container()
    config = container.get(ProjectStore).resolve_config()
    engine = container.get(RuleEngine)
    catalogs = container.get(SourceCatalogStore)
    try:
        result = check_source_packs(root=config.root, catalogs=catalogs, engine=engine)
    except OPERATIONAL_ERRORS as error:
        result = StepFailedError(messages=[str(error)])
    log_step_messages(result)
    if not report_results(
        command="packs validate",
        results={"packs": result},
        json_output=json_output,
    ):
        raise typer.Exit(1)


@app.command()
def upgrade(
    *,
    sources: SourceNames = None,
    dry_run: DryRun = False,
) -> None:
    """Move sources to their newest commits (default: all)."""
    changes = build_locker().upgrade(names=sources or [], dry_run=dry_run)
    if dry_run:
        write_output("Dry run, nothing written:\n")
    print_upgrades(changes)


@app.command(name="list")
def listing(*, json_output: SourcesJsonOutput = False) -> None:
    """List every source's packs and checks."""
    container = build_container()
    config = container.get(ProjectStore).resolve_config()
    ports = container.get(PackPorts)
    described = describe_sources(
        config=config, lock=ports.projects.read_lock(config.lock_file), ports=ports
    )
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
