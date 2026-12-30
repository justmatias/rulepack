import json
import os
import runpy
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

from rulepack.adapters.cli import main

from .helpers import RunCommand

CONCRETE_ADAPTER_PREFIXES = (
    "rulepack.adapters.engine",
    "rulepack.adapters.vcs",
    "rulepack.adapters.storage",
    "rulepack.adapters.sessions",
    "rulepack.adapters.harnesses",
)
HOOK_PREFIXES = (
    "rulepack.adapters.sessions",
    "rulepack.adapters.harnesses",
    "rulepack.core.hook",
    "rulepack.core.models.hook",
)


def test_prints_package_version_when_called_with_version_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_module_entrypoint_exits_with_version_when_run_as_main(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["rulepack", "--version"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("rulepack", run_name="__main__")

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"rulepack {metadata.version('rulepack')}\n"


def test_packs_prints_usage_when_called_without_a_subcommand(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("packs")

    assert completed.returncode == 2
    assert (
        "Usage: rulepack packs [OPTIONS] COMMAND" in completed.stdout + completed.stderr
    )


@pytest.mark.parametrize(
    ("arguments", "detail"),
    [((), "Missing command"), (("unknown",), "No such command")],
    ids=["missing", "unknown"],
)
def test_root_writes_usage_errors_to_stderr_when_command_is_invalid(
    *,
    arguments: tuple[str, ...],
    detail: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(list(arguments)) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert detail in captured.err


def test_root_lists_commands_when_short_help_is_requested(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("-h")

    assert completed.returncode == 0, completed.stderr
    assert "Commands:" in completed.stdout
    assert completed.stderr == ""


def test_hook_lists_events_when_short_help_is_requested(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("hook", "-h")

    assert completed.returncode == 0, completed.stderr
    assert "post-edit" in completed.stdout
    assert "stop" in completed.stdout
    assert completed.stderr == ""


@pytest.mark.parametrize(
    ("arguments", "expected_commands", "forbidden_prefixes"),
    [
        (
            ("--version",),
            [],
            ("rulepack.injections", "dishka", *CONCRETE_ADAPTER_PREFIXES),
        ),
        (
            ("--help",),
            [],
            ("rulepack.injections", "dishka", *CONCRETE_ADAPTER_PREFIXES),
        ),
        (
            ("test", "--help"),
            ["rulepack.adapters.cli.commands.test"],
            CONCRETE_ADAPTER_PREFIXES,
        ),
        (
            ("lint", "--json"),
            ["rulepack.adapters.cli.commands.lint"],
            (*HOOK_PREFIXES, "sqlite3"),
        ),
        (
            ("init",),
            ["rulepack.adapters.cli.commands.init"],
            (
                "rulepack.adapters.engine",
                "rulepack.adapters.vcs",
                *HOOK_PREFIXES,
                "sqlite3",
            ),
        ),
        (
            ("test", "--json"),
            ["rulepack.adapters.cli.commands.test"],
            ("rulepack.adapters.vcs", *HOOK_PREFIXES, "sqlite3"),
        ),
    ],
    ids=["version", "help", "command-help", "lint", "init", "test"],
)
def test_cli_imports_only_needed_command_and_adapters_when_invoked(
    *,
    arguments: tuple[str, ...],
    expected_commands: list[str],
    forbidden_prefixes: tuple[str, ...],
    tmp_path: Path,
) -> None:
    script = (
        "import json, sys;"
        "from rulepack.adapters.cli import main;"
        f"exit_code = main({list(arguments)!r});"
        "commands = sorted("
        "m for m in sys.modules if m.startswith('rulepack.adapters.cli.commands.')"
        ");"
        f"prefixes = {forbidden_prefixes!r};"
        "forbidden = sorted("
        "m for m in sys.modules"
        " if any(m == p or m.startswith(p + '.') for p in prefixes)"
        ");"
        "print(json.dumps({"
        "'exit_code': exit_code, 'commands': commands, 'forbidden': forbidden"
        "}))"
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("COVERAGE_")
    }

    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    loaded = json.loads(completed.stdout.splitlines()[-1])
    assert loaded == {
        "exit_code": 0,
        "commands": expected_commands,
        "forbidden": [],
    }


def test_root_suggests_the_closest_command_when_a_name_is_mistyped(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("lnt")

    assert completed.returncode == 2
    assert "Did you mean 'lint'?" in completed.stderr
