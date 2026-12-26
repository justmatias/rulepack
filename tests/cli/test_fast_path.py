import errno
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.cli.fast_path import PacifiedStream, parse

from .helpers import run_python


@pytest.mark.usefixtures("_write_violating_target")
def test_lint_matches_typer_when_the_fast_path_takes_it(
    *,
    fast_lint_arguments: tuple[str, ...],
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    run_through_typer: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert parse(["lint", *fast_lint_arguments]) is not None

    fast = run_rulepack("lint", *fast_lint_arguments, working_directory=lint_sandbox)
    typer = run_through_typer(
        "lint", *fast_lint_arguments, working_directory=lint_sandbox
    )

    assert (fast.returncode, fast.stdout, fast.stderr) == (
        typer.returncode,
        typer.stdout,
        typer.stderr,
    )


@pytest.mark.usefixtures("_write_violating_target")
def test_hook_matches_typer_when_the_fast_path_takes_it(
    *,
    fast_hook_invocation: tuple[str, ...],
    lint_sandbox: Path,
    feed_edit_payload: Callable[[], None],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    run_through_typer: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert parse(list(fast_hook_invocation)) is not None

    feed_edit_payload()
    fast = run_rulepack(*fast_hook_invocation, working_directory=lint_sandbox)
    feed_edit_payload()
    typer = run_through_typer(*fast_hook_invocation, working_directory=lint_sandbox)

    assert fast.stderr or fast.stdout
    assert (fast.returncode, fast.stdout, fast.stderr) == (
        typer.returncode,
        typer.stdout,
        typer.stderr,
    )


def test_fast_path_declines_when_only_typer_can_answer(
    typer_arguments: tuple[str, ...],
) -> None:
    assert parse(list(typer_arguments)) is None


def test_fast_path_reads_the_process_arguments_when_none_are_passed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["rulepack"])
    assert parse(None) is None

    monkeypatch.setattr(sys, "argv", ["rulepack", "lint"])

    assert parse(None) is not None


@pytest.mark.usefixtures("_write_violating_target", "_deny_file_reads")
def test_lint_leaves_the_usage_error_to_typer_when_a_file_is_unreadable(
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack("lint", "target.py", working_directory=lint_sandbox)

    assert result.returncode == 2
    assert "is not readable" in result.stderr


@pytest.mark.usefixtures("_interrupt_lint")
def test_lint_ends_as_under_typer_when_it_is_interrupted(
    *,
    lint_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    run_through_typer: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    results = []
    for run in (run_rulepack, run_through_typer):
        # A closed pipe replaces the streams for the rest of the process.
        with monkeypatch.context() as streams:
            streams.setattr(sys, "stdout", sys.stdout)
            streams.setattr(sys, "stderr", sys.stderr)
            completed = run("lint", working_directory=lint_sandbox)
        results.append((completed.returncode, completed.stdout, completed.stderr))

    assert results[0][0] != 0
    assert results[0] == results[1]


def test_closed_pipe_stream_passes_writes_through_when_written_to() -> None:
    stream = Mock()

    PacifiedStream(stream).write("text")

    stream.write.assert_called_once_with("text")


def test_closed_pipe_stream_ignores_only_a_broken_pipe_when_flushed() -> None:
    broken = Mock(**{"flush.side_effect": OSError(errno.EPIPE, "Broken pipe")})
    full = Mock(**{"flush.side_effect": OSError(errno.ENOSPC, "No space")})

    PacifiedStream(broken).flush()

    with pytest.raises(OSError, match="No space"):
        PacifiedStream(full).flush()


@pytest.mark.usefixtures("_write_violating_target")
def test_hot_commands_skip_unused_imports_when_run(
    *,
    hot_arguments: tuple[str, ...],
    unused_modules: list[str],
    lint_sandbox: Path,
) -> None:
    script = (
        "import sys;"
        "from rulepack import cli;"
        f"cli.main({list(hot_arguments)!r});"
        f"print([name for name in {unused_modules!r} if name in sys.modules])"
    )

    lines = run_python(
        script=script,
        cwd=lint_sandbox,
        stdin='{"tool_input": {"file_path": "target.py"}}',
    )

    assert lines[-1] == "[]"
