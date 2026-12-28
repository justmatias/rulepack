import pytest

from rulepack.hook.discovery import chains_commands


@pytest.mark.parametrize(
    ("command", "chains"),
    [
        ("rulepack hook stop", False),
        ("rulepack hook stop\n", False),
        ("rulepack hook stop 2>&1", False),
        ("rulepack hook stop &>log >|other <&0", False),
        ("rulepack hook stop --note 'a; b' \"c && d\" e\\;f", False),
        ("format && rulepack hook stop", True),
        ("rulepack hook stop || true", True),
        ("rulepack hook stop; notify", True),
        ("rulepack hook stop | tee log", True),
        ("rulepack hook stop |& tee log", True),
        ("rulepack hook stop &", True),
        ("rulepack hook stop\nnotify", True),
    ],
)
def test_chains_commands_when_an_operator_is_outside_quotes(
    command: str, chains: bool
) -> None:
    assert chains_commands(command) is chains
