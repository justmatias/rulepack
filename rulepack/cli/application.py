import logging
from importlib import metadata
from typing import Annotated, cast

import typer
from typer.core import TyperCommand, TyperGroup

from rulepack.errors import OPERATIONAL_ERRORS

from .commands import COMMAND_ADDERS
from .output import write_output

logger = logging.getLogger(__name__)


def load_command(name: str) -> TyperCommand | TyperGroup:
    """Import one command's module and build its command."""
    registry = typer.Typer(rich_markup_mode=None)
    COMMAND_ADDERS[name](registry, name)
    command = typer.main.get_group(registry).commands[name]
    return cast("TyperCommand | TyperGroup", command)


class LazyCommandGroup(TyperGroup):
    """A group that imports a command's module only when that command is needed."""

    def list_commands(self, _ctx: object) -> list[str]:
        return list(COMMAND_ADDERS)

    def get_command(
        self, _ctx: object, cmd_name: str
    ) -> TyperCommand | TyperGroup | None:
        if cmd_name in COMMAND_ADDERS:
            return load_command(cmd_name)
        # Typer suggests a mistyped name from the registered commands only.
        for name in COMMAND_ADDERS:
            self.add_command(load_command(name), name)
        return None


app = typer.Typer(
    cls=LazyCommandGroup,
    help="Run ast-grep checks from shared, versioned rule packs.",
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    rich_markup_mode=None,
    pretty_exceptions_enable=False,
)


def print_version(value: bool) -> None:
    if value:
        write_output(f"rulepack {metadata.version('rulepack')}\n")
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
