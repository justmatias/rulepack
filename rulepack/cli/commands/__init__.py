# Each branch imports its command inside, so one command's feature packages stay
# out of the others, and Import Linter still sees every import.
# pylint: disable=import-outside-toplevel

from typer import Typer

# The only list of commands, in the order `rulepack --help` shows them.
COMMAND_NAMES = ("config", "init", "lint", "test", "hook", "packs")


def add_command(registry: Typer, name: str) -> bool:
    """Import one command's module and register it on `registry`."""
    match name:
        case "config":
            from .config import describe

            registry.command(name)(describe)
        case "init":
            from .init import scaffold

            registry.command(name)(scaffold)
        case "lint":
            from .lint import scan

            registry.command(name)(scan)
        case "test":
            from .test import run

            registry.command(name)(run)
        case "hook":
            from .hook import app

            registry.add_typer(app, name=name)
        case "packs":
            from .packs import app

            registry.add_typer(app, name=name)
        case _:
            return False
    return True
