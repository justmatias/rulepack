from pathlib import Path
from pkgutil import iter_modules

from rulepack.adapters import cli

from .helpers import RunCommand


def test_each_command_prints_help_when_invoked_by_its_module_name(
    run_rulepack: RunCommand,
) -> None:
    assert cli.__file__ is not None
    modules = list(iter_modules([str(Path(cli.__file__).parent / "commands")]))
    assert modules
    for module in modules:
        result = run_rulepack(module.name, "--help")

        assert result.returncode == 0, result.stderr
        assert f"Usage: rulepack {module.name}" in result.stdout
