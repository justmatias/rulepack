import logging
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from rulepack.adapters.runtime import (
    copy_environment_with_path_prefix,
    load_settings,
    run_process,
)
from rulepack.core.errors import LintError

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
    raise LintError(
        f"{name!r} was not found next to {sys.executable} or on PATH; "
        "reinstall rulepack (uv tool install --editable <checkout>)"
    )


def describe_exit(*, subcommand: str, returncode: int) -> str:
    return f"ast-grep {subcommand} exited with code {returncode}"


def decode_output(output: bytes) -> str:
    return output.decode("utf-8", errors="replace").replace("\r\n", "\n")


def run_tool(*, command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    # Windows ast-grep needs the VC runtime DLL shipped in the Python base prefix.
    try:
        completed = run_process(
            command=command,
            cwd=root,
            env=copy_environment_with_path_prefix(sys.base_prefix),
            timeout=load_settings().RULEPACK_AST_GREP_TIMEOUT,
        )
    except TimeoutError as error:
        raise LintError(f"ast-grep {command[1]} {error}") from error
    except OSError as error:
        raise LintError(f"failed to run {command[0]!r}: {error}") from error
    return subprocess.CompletedProcess(
        args=command,
        returncode=completed.returncode,
        stdout=decode_output(completed.stdout),
        stderr=decode_output(completed.stderr),
    )
