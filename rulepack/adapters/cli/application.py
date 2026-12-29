import logging
from importlib import metadata
from typing import Annotated

import typer
from typer._click import Command, HelpFormatter
from typer.core import TyperGroup

from rulepack.adapters.runtime import SettingsError
from rulepack.core.errors import OPERATIONAL_ERRORS

from .commands import COMMANDS, add_command
from .output import write_output

logger = logging.getLogger(__name__)


class LazyCommandGroup(TyperGroup):
    """A group that imports a command's module only when that command is needed."""

    def list_commands(self, _ctx: object) -> list[str]:
        return list(COMMANDS)

    def format_commands(self, ctx: object, formatter: HelpFormatter) -> None:
        rows = [(name, COMMANDS[name]) for name in self.list_commands(ctx)]
        with formatter.section("Commands"):
            formatter.write_dl(rows)

    def get_command(self, _ctx: object, cmd_name: str) -> Command | None:
        registry = typer.Typer(rich_markup_mode=None)
        if add_command(registry, cmd_name):
            return typer.main.get_group(registry).commands[cmd_name]
        # Typer suggests a mistyped name from the registered commands only.
        for name in COMMANDS:
            add_command(registry, name)
        for name, command in typer.main.get_group(registry).commands.items():
            self.add_command(command, name)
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
    except (*OPERATIONAL_ERRORS, SettingsError) as error:
        logger.error("rulepack: %s", error)
        return 2
