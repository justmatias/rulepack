import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from rulepack.core.shared import limit_timeout


def find_git_root(start: Path) -> Path | None:
    """Return the nearest ancestor directory containing `.git`, or None."""
    return next(
        (
            directory
            for directory in (start, *start.parents)
            if (directory / ".git").exists()
        ),
        None,
    )


def run_git_process(
    *arguments: str,
    cwd: Path | None = None,
    timeout: float | None = None,
    stdin: bytes | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run git and capture its output, within the active deadline.

    Output goes through files: helpers that git spawns would hold pipes open
    past a timeout and block the caller.
    """
    command = ["git", *arguments]
    timeout = limit_timeout(timeout)
    with (
        tempfile.TemporaryFile() as stdout_file,
        tempfile.TemporaryFile() as stderr_file,
    ):
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            input=stdin,
            stdout=stdout_file,
            stderr=stderr_file,
            timeout=timeout,
            check=False,
        )
        stdout_file.seek(0)
        stderr_file.seek(0)
        return subprocess.CompletedProcess(
            args=command,
            returncode=completed.returncode,
            stdout=stdout_file.read(),
            stderr=stderr_file.read(),
        )
