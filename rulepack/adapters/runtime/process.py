import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from rulepack.core.shared import limit_timeout


def run_process(
    *,
    command: list[str],
    cwd: Path | None = None,
    timeout: float | None = None,
    stdin: bytes | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run a command and capture its output, within the active deadline.

    Raises `OSError` when the command cannot start, and its subclass
    `TimeoutError` when its time runs out.

    Output goes through files: helpers that the command spawns would hold pipes
    open past a timeout and block the caller.
    """
    timeout = limit_timeout(timeout)
    if timeout == 0:
        # subprocess.run accepts a process that exits before it first checks the time.
        raise TimeoutError("timed out before it started")
    with (
        tempfile.TemporaryFile() as stdout_file,
        tempfile.TemporaryFile() as stderr_file,
    ):
        try:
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
        except subprocess.TimeoutExpired as error:
            # Not error.timeout: POSIX sets it to the time left, not the limit.
            raise TimeoutError(f"timed out after {timeout:g}s") from error
        stdout_file.seek(0)
        stderr_file.seek(0)
        return subprocess.CompletedProcess(
            args=command,
            returncode=completed.returncode,
            stdout=stdout_file.read(),
            stderr=stderr_file.read(),
        )
