from rulepack import cli


def test_matches_registered_commands_when_checking_protected_cli_modules(
    protected_cli_modules: set[str],
) -> None:
    assert protected_cli_modules == set(cli.COMMANDS.values())


def test_keeps_shared_cli_helpers_usable_when_checking_protected_cli_modules(
    protected_cli_modules: set[str],
) -> None:
    assert {"rulepack.cli.options", "rulepack.cli.report"}.isdisjoint(
        protected_cli_modules
    )
