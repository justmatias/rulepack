import pytest
from pydantic import ValidationError

from rulepack.core.hook.hook_files import (
    chains_commands,
    list_registrations,
    parse_rulepack_command,
)
from rulepack.core.models.hook import (
    ANTIGRAVITY_SETUP,
    HookRegistration,
    RulepackCommand,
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
    ("command", "executable", "event"),
    [
        ("ruff format . && rulepack hook post-edit", "rulepack", "post-edit"),
        ("ruff||rulepack hook stop;", "rulepack", "stop"),
        ("ruff\nuv run \\\nrulepack hook stop", "uv", "stop"),
        ("cd src; LEVEL=1 rulepack hook stop", "rulepack", "stop"),
        ("uv run --with 'a;b' rulepack hook stop", "uv", "stop"),
        ("rulepack hook; notify", "rulepack", ""),
    ],
)
def test_parse_rulepack_command_finds_the_program_when_words_precede_rulepack(
    *, command: str, executable: str, event: str
) -> None:
    parsed = parse_rulepack_command(command)

    assert parsed is not None
    assert (parsed.executable, parsed.event) == (executable, event)


def test_list_registrations_ignores_non_table_keys_when_named_set_file_has_metadata() -> (
    None
):
    document: dict[str, object] = {
        "version": 1,
        "tags": ["lint"],
        "rulepack": {"Stop": [{"type": "command", "command": "rulepack hook stop"}]},
    }

    registrations = list_registrations(harness=ANTIGRAVITY_SETUP, document=document)

    assert registrations == [
        HookRegistration(
            harness_event="Stop",
            matcher=None,
            command="rulepack hook stop",
            hook_set="rulepack",
            rulepack=RulepackCommand(executable="rulepack", event="stop"),
        )
    ]


def test_list_registrations_fails_when_rulepack_hook_set_is_not_a_table() -> None:
    with pytest.raises(ValidationError):
        list_registrations(harness=ANTIGRAVITY_SETUP, document={"rulepack": 1})
