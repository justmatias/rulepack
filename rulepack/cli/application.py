import logging
from importlib import metadata
from typing import Annotated

import typer

from .commands import config, hook, init, lint, packs, test
from .errors import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

app = typer.Typer(
    help="Run ast-grep checks from shared, versioned rule packs.",
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    rich_markup_mode=None,
    pretty_exceptions_enable=False,
)
app.command("config")(config.describe)
app.add_typer(hook.app, name="hook")
app.command("init")(init.scaffold)
app.command("lint")(lint.scan)
app.add_typer(packs.app, name="packs")
app.command("test")(test.run)


def print_version(value: bool) -> None:
    if value:
        typer.echo(f"rulepack {metadata.version('rulepack')}")
        raise typer.Exit()


@app.callback()
def configure(
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=print_version,
            is_eager=True,
            expose_value=False,
            help="Show the installed version and exit.",
        ),
    ] = False,
) -> None:
    """Run a Rulepack command."""


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        return int(app(args=argv, prog_name="rulepack", windows_expand_args=False) or 0)
    except SystemExit as error:
        return int(error.code or 0)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack: %s", error)
        return 2
