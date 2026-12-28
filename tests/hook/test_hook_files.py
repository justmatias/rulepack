import pytest

from rulepack.hook.hook_files import (
    RulepackCommand,
    chains_commands,
    parse_rulepack_command,
)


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
        ("rulepack hook stop --note 'done' && notify 'user'", True),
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


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        pytest.param(
            "rulepack hook post-edit",
            RulepackCommand(executable="rulepack", event="post-edit"),
            id="direct",
        ),
        pytest.param(
            "ruff format . && rulepack hook post-edit",
            RulepackCommand(executable="rulepack", event="post-edit"),
            id="and-chain",
        ),
        pytest.param(
            "ruff format .; rulepack hook post-edit --min-severity error",
            RulepackCommand(executable="rulepack", event="post-edit"),
            id="semicolon-chain-with-options",
        ),
        pytest.param(
            "ruff||rulepack hook stop;",
            RulepackCommand(executable="rulepack", event="stop"),
            id="unspaced-operators",
        ),
        pytest.param(
            "uv run rulepack hook stop",
            RulepackCommand(executable="uv", event="stop"),
            id="wrapper",
        ),
        pytest.param(
            "ruff . && uv run rulepack hook stop",
            RulepackCommand(executable="uv", event="stop"),
            id="chained-wrapper",
        ),
        pytest.param(
            "LEVEL=1 rulepack hook stop",
            RulepackCommand(executable="rulepack", event="stop"),
            id="after-assignment",
        ),
        pytest.param(
            "/usr/bin/rulepack hook stop",
            RulepackCommand(executable="/usr/bin/rulepack", event="stop"),
            id="absolute-posix-path",
        ),
        pytest.param(
            r"C:\tools\rulepack.exe hook stop",
            RulepackCommand(executable=r"C:\tools\rulepack.exe", event="stop"),
            id="absolute-windows-path",
        ),
        pytest.param(
            r'"C:\Program Files\rulepack.exe" hook stop',
            RulepackCommand(executable=r"C:\Program Files\rulepack.exe", event="stop"),
            id="quoted-windows-path",
        ),
    ],
)
def test_parse_rulepack_command_finds_started_program_when_command_chains_wraps_or_has_path(
    *, command: str, expected: RulepackCommand
) -> None:
    assert parse_rulepack_command(command) == expected
