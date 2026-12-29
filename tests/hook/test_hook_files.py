import pytest

from rulepack.hook.hook_files import chains_commands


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
        ("rulepack hook stop\r\n", False),
        ("rulepack hook stop\rnotify", True),
        ("rulepack hook stop $(notify)", True),
        ("rulepack hook stop `notify`", True),
        ('rulepack hook stop --note "$(notify)"', True),
        ('rulepack hook stop --note "`notify`"', True),
        ('rulepack hook stop --note "\\\\$(notify)"', True),
        ("rulepack hook stop '$(notify)' '`notify`'", False),
        ("rulepack hook stop \\$(notify\\) \\`notify\\`", False),
        ('rulepack hook stop "\\$(notify) \\`notify\\`"', False),
        ('"$CLAUDE_PROJECT_DIR/.venv/bin/rulepack" hook stop', False),
    ],
)
def test_chains_commands_when_the_shell_would_run_a_second_command(
    command: str, chains: bool
) -> None:
    assert chains_commands(command) is chains
