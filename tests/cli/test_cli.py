import subprocess
import sys
from importlib import metadata

import pytest

from rulepack import cli

from .helpers import RunCommand


def test_prints_package_version_when_called_with_version_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--version"]) == 0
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
    assert cli.main(list(arguments)) == 2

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
    ("arguments", "expected"),
    [(("--version",), []), (("test", "--help"), ["rulepack.cli.commands.test"])],
    ids=["version", "one-command"],
)
def test_root_imports_only_that_command_when_one_is_invoked(
    arguments: tuple[str, ...], expected: list[str]
) -> None:
    script = (
        "import sys;"
        "from rulepack import cli;"
        f"cli.main({list(arguments)!r});"
        "print(sorted(m for m in sys.modules if m.startswith('rulepack.cli.commands.')))"
    )

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines()[-1] == str(expected)


def test_root_suggests_the_closest_command_when_a_name_is_mistyped(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("lnt")

    assert completed.returncode == 2
    assert "Did you mean 'lint'?" in completed.stderr


def test_lint_leaves_hook_code_unloaded_when_it_builds_its_ports() -> None:
    script = (
        "import sys;"
        "from rulepack.core.ports import LintPorts;"
        "from rulepack.injections import build_container;"
        "build_container().get(LintPorts);"
        "print([m for m in sys.modules if 'hook' in m.split('.')[-1]"
        " and m.startswith(('rulepack.core.models', 'rulepack.core.hook',"
        " 'rulepack.adapters'))])"
    )

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines()[-1] == "[]"
