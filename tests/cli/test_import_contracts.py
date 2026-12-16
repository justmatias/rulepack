from rulepack import cli


def test_matches_registered_commands_when_checking_protected_cli_modules(
    protected_cli_modules: set[str],
) -> None:
    assert protected_cli_modules == set(cli.COMMANDS.values())
