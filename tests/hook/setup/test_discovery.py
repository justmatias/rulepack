from rulepack.hook.setup.discovery import chains_commands


def test_chains_commands_when_an_operator_is_outside_quotes(
    chain_case: tuple[str, bool],
) -> None:
    command, chains = chain_case

    assert chains_commands(command) is chains
