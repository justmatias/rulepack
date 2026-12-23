# Each function imports its command inside, so one command's feature packages stay
# out of the others, and Import Linter still sees every import.
# pylint: disable=import-outside-toplevel

from collections.abc import Callable

from typer import Typer


def add_config(registry: Typer, name: str) -> None:
    from .config import describe

    registry.command(name)(describe)


def add_init(registry: Typer, name: str) -> None:
    from .init import scaffold

    registry.command(name)(scaffold)


def add_lint(registry: Typer, name: str) -> None:
    from .lint import scan

    registry.command(name)(scan)


def add_test(registry: Typer, name: str) -> None:
    from .test import run

    registry.command(name)(run)


def add_hook(registry: Typer, name: str) -> None:
    from .hook import app

    registry.add_typer(app, name=name)


def add_packs(registry: Typer, name: str) -> None:
    from .packs import app

    registry.add_typer(app, name=name)


# The only list of commands, in the order `rulepack --help` shows them.
COMMAND_ADDERS: dict[str, Callable[[Typer, str], None]] = {
    "config": add_config,
    "init": add_init,
    "lint": add_lint,
    "test": add_test,
    "hook": add_hook,
    "packs": add_packs,
}
