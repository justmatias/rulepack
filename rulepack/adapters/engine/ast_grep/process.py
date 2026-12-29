import logging
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from rulepack.adapters.runtime import (
    copy_environment_with_path_prefix,
    load_settings,
)
from rulepack.core.errors import ToolNotFoundError
from rulepack.core.shared import limit_timeout

logger = logging.getLogger(__name__)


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
    timeout = limit_timeout(load_settings().RULEPACK_AST_GREP_TIMEOUT)
    # Windows ast-grep needs the VC runtime DLL shipped in the Python base prefix.
    try:
        return subprocess.run(
            command,
            cwd=root,
            env=copy_environment_with_path_prefix(sys.base_prefix),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        # Not error.timeout: POSIX sets it to the time left, not the limit.
        message = f"ast-grep {command[1]} timed out after {timeout:g}s"
        raise TimeoutError(message) from error
    except OSError as error:
        raise OSError(f"failed to run {command[0]!r}: {error}") from error
