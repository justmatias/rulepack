from .helpers import RunCommand, command_module_names


def test_each_command_prints_help_when_invoked_by_its_module_name(
    run_rulepack: RunCommand,
) -> None:
    for name in command_module_names():
        result = run_rulepack(name, "--help")

        assert result.returncode == 0, result.stderr
        assert f"Usage: rulepack {name}" in result.stdout
