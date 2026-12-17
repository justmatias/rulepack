import pkgutil

from rulepack import cli
from rulepack.cli import commands


def test_registers_every_module_in_commands_package() -> None:
    command_modules = {
        f"{commands.__name__}.{module.name}"
        for module in pkgutil.iter_modules(commands.__path__)
    }
    assert command_modules == set(cli.COMMANDS.values())
