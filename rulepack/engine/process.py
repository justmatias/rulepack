import logging
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from rulepack.utils import limit_timeout

logger = logging.getLogger(__name__)


class ToolNotFoundError(OSError):
    pass


def locate_tool(name: str) -> str:
    """The tool installed with rulepack wins over whatever is on PATH."""
    directories = [Path(sysconfig.get_path("scripts")), Path(sys.executable).parent]
    for directory in directories:
        for candidate in (directory / name, directory / f"{name}.exe"):
            if candidate.is_file():
                return str(candidate)
    if found := shutil.which(name):
        return found
    raise ToolNotFoundError(
        f"{name!r} was not found next to {sys.executable} or on PATH; "
        "reinstall rulepack (uv tool install --editable <checkout>)"
    )


def describe_exit(*, subcommand: str, returncode: int) -> str:
    """The message for an ast-grep failure that wrote no diagnostics."""
    return f"ast-grep {subcommand} exited with code {returncode}"


def run_tool(*, command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    # Windows ast-grep needs the VC runtime DLL shipped in the Python base prefix.
    entries = [sys.base_prefix, os.environ.get("PATH")]
    search_path = os.pathsep.join([entry for entry in entries if entry])
    try:
        return subprocess.run(
            command,
            cwd=root,
            env={**os.environ, "PATH": search_path},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=limit_timeout(None),
            check=False,
        )
    except OSError as error:
        raise OSError(f"failed to run {command[0]!r}: {error}") from error
