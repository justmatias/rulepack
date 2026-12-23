import logging
from importlib import metadata
from typing import Annotated, cast

import typer
from typer.core import TyperCommand, TyperGroup

from .errors import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

COMMAND_NAMES = ("config", "init", "lint", "test", "hook", "packs")


def load_command(name: str) -> TyperCommand | TyperGroup:
    """Import one command's module and build its command."""
    # An import per case keeps each command's feature packages out of the others,
    # and Import Linter still sees every one.
    # pylint: disable=import-outside-toplevel
    registry = typer.Typer(rich_markup_mode=None)
    match name:
        case "config":
            from .commands import config

            registry.command(name)(config.describe)
        case "hook":
            from .commands import hook

            registry.add_typer(hook.app, name=name)
        case "init":
            from .commands import init

            registry.command(name)(init.scaffold)
        case "lint":
            from .commands import lint

            registry.command(name)(lint.scan)
        case "packs":
            from .commands import packs

            registry.add_typer(packs.app, name=name)
        case _:  # "test"
            from .commands import test

            registry.command(name)(test.run)
    command = typer.main.get_group(registry).commands[name]
    return cast("TyperCommand | TyperGroup", command)


class LazyCommandGroup(TyperGroup):
    """A group that imports a command's module only when that command is needed."""

    def list_commands(self, _ctx: object) -> list[str]:
        return list(COMMAND_NAMES)

    def get_command(
        self, _ctx: object, cmd_name: str
    ) -> TyperCommand | TyperGroup | None:
        if cmd_name in COMMAND_NAMES:
            return load_command(cmd_name)
        # Typer suggests a mistyped name from the registered commands only.
        for name in COMMAND_NAMES:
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
