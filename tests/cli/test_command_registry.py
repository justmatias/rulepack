import subprocess
from collections.abc import Callable
from pkgutil import iter_modules

from rulepack.cli import commands


def test_each_command_prints_help_when_invoked_by_its_module_name(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    for module in iter_modules(commands.__path__):
        result = run_rulepack(module.name, "--help")

        assert result.returncode == 0, result.stderr
        assert f"Usage: rulepack {module.name}" in result.stdout
