import pkgutil

from rulepack import cli
from rulepack.cli import commands


def test_commands_registry_matches_modules_when_pkgutil_iterates_commands() -> None:
    command_modules = {
        f"{commands.__name__}.{module.name}"
        for module in pkgutil.iter_modules(commands.__path__)
    }
    assert command_modules == {module.__name__ for module in cli.COMMANDS.values()}
