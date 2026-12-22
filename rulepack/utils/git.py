import subprocess
import tempfile
from pathlib import Path

from .deadline import limit_timeout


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


def run_git(
    *arguments: str,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run git with output redirected to temporary files to avoid pipe deadlocks."""
    command = ["git", *arguments]
    effective_timeout = limit_timeout(timeout)
    with (
        tempfile.TemporaryFile() as stdout_file,
        tempfile.TemporaryFile() as stderr_file,
    ):
        completed = subprocess.run(
            command,
            cwd=cwd,
            stdout=stdout_file,
            stderr=stderr_file,
            timeout=effective_timeout,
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
