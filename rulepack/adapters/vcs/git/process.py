import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from rulepack.core.shared import limit_timeout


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
    if timeout == 0:
        # subprocess.run accepts a git that exits before it first checks the time.
        raise subprocess.TimeoutExpired(command, timeout)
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
