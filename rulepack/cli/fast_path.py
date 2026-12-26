# Each parser imports its handler inside, so one command's feature packages stay
# out of the other.
# pylint: disable=import-outside-toplevel

import errno
import os
import sys
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Literal, TextIO, cast

# rulepack.hook's HookEvent, without importing the hook package for `lint`.
HookEvent = Literal["post-edit", "stop"]


def read_value(argument: str, remaining: Iterator[str]) -> str | None:
    """The value of `--option=value` or `--option value`, unless it needs Typer."""
    _, equals, value = argument.partition("=")
    if not equals:
        value = next(remaining, "-")
    return None if value.startswith("-") else value


def parse_lint(arguments: list[str]) -> Callable[[], int] | None:
    from .lint import LintOptions, run_lint

    flags: set[str] = set()
    files: list[Path] = []
    base_ref: str | None = None
    remaining = iter(arguments)
    for argument in remaining:
        if argument == "--":
            files.extend([Path(name) for name in remaining])
        elif argument in {"--changed", "--changed-lines", "--personal-rules", "--json"}:
            flags.add(argument)
        elif argument == "--base-ref" or argument.startswith("--base-ref="):
            base_ref = read_value(argument, remaining)
            if base_ref is None:
                return None
        elif argument.startswith("-") and argument != "-":
            return None
        else:
            files.append(Path(argument))
    # Typer refuses a file it cannot read, with a usage error.
    if any(os.path.exists(file) and not os.access(file, os.R_OK) for file in files):
        return None
    options = LintOptions(
        changed="--changed" in flags,
        files=files or None,
        base_ref=base_ref,
        changed_lines_only="--changed-lines" in flags,
        personal_rules="--personal-rules" in flags,
        json_output="--json" in flags,
    )
    if options.find_usage_error():
        return None
    return partial(run_lint, options)


def parse_hook(event: HookEvent, arguments: list[str]) -> Callable[[], int] | None:
    from rulepack.config import SEVERITY_ORDER, Severity

    from .hook import deliver_hook_event

    min_severity: Severity | None = None
    remaining = iter(arguments)
    for argument in remaining:
        if argument != "--min-severity" and not argument.startswith("--min-severity="):
            return None
        value = read_value(argument, remaining)
        min_severity = next((known for known in SEVERITY_ORDER if known == value), None)
        if min_severity is None:
            return None
    return partial(deliver_hook_event, event=event, min_severity=min_severity)


def parse(argv: list[str] | None) -> Callable[[], int] | None:
    """The command to run without Typer, or None when Typer must handle `argv`.

    Only what Typer reads the same way is accepted. Everything else, including help
    and every usage error, is left to Typer.
    """
    match sys.argv[1:] if argv is None else argv:
        case ["lint", *arguments]:
            return parse_lint(arguments)
        case ["hook", "post-edit", *arguments]:
            return parse_hook("post-edit", arguments)
        case ["hook", "stop", *arguments]:
            return parse_hook("stop", arguments)
    return None


class PacifiedStream:
    """Click's `PacifyFlushWrapper`: keeps the exit-time flush of a closed pipe quiet."""

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream

    def write(self, text: str) -> int:
        return self.stream.write(text)

    def flush(self) -> None:
        try:
            self.stream.flush()
        except OSError as error:
            if error.errno != errno.EPIPE:
                raise


def run_like_typer(command: Callable[[], int]) -> int:
    """Run the command, ending an interrupt or a closed pipe as Typer does."""
    try:
        return command()
    except EOFError:
        sys.stderr.write("\nAborted!\n")
        sys.stderr.flush()
        return 1
    except KeyboardInterrupt:
        return 130
    except OSError as error:
        if error.errno != errno.EPIPE:
            raise
        sys.stdout = cast(TextIO, PacifiedStream(sys.stdout))
        sys.stderr = cast(TextIO, PacifiedStream(sys.stderr))
        return 1
