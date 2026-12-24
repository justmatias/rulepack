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


def tool_environment() -> dict[str, str] | None:
    """The child environment for a tool.

    On Windows, `ast-grep.exe` needs the runtime DLLs installed beside the base
    Python interpreter, which the loader only finds on PATH.
    """
    if sys.platform != "win32":
        return None
    environment = dict(os.environ)
    parts = [sys.base_prefix, environment.get("PATH", "")]
    environment["PATH"] = os.pathsep.join(part for part in parts if part)
    return environment


def run_tool(*, command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    try:
        return subprocess.run(
            command,
            cwd=root,
            env=tool_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=limit_timeout(None),
            check=False,
        )
    except OSError as error:
        raise OSError(f"failed to run {command[0]!r}: {error}") from error
