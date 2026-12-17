import logging
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)


class ToolNotFoundError(Exception):
    pass


def find_tool(name: str) -> str:
    """The tool installed with rulepack wins over whatever is on PATH."""
    directories = [Path(sysconfig.get_path("scripts")), Path(sys.executable).parent]
    for directory in directories:
        for candidate in (directory / name, directory / f"{name}.exe"):
            if candidate.is_file():
                return str(candidate)
    if found := shutil.which(name):
        return found
    raise ToolNotFoundError(
        f"'{name}' was not found next to {sys.executable} or on PATH; "
        "reinstall rulepack (uv tool install --editable <checkout>)"
    )


def run_tool(
    *, command: list[str], root: Path, capture_output: bool
) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    try:
        return subprocess.run(
            command,
            cwd=root,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        raise OSError(f"failed to run '{command[0]}': {error}") from error


def collect_output_lines(completed: subprocess.CompletedProcess[str]) -> list[str]:
    return [
        line
        for line in f"{completed.stdout or ''}{completed.stderr or ''}".splitlines()
        if line.strip()
    ]


def run_scan(
    *,
    root: Path,
    sgconfig: Path,
    files: list[str] | None = None,
    excludes: tuple[str, ...] = (),
    output: Literal["text", "json", "sarif"] = "text",
) -> subprocess.CompletedProcess[str]:
    command = [find_tool("ast-grep"), "scan", "-c", str(sgconfig)]
    if output == "sarif":
        command.extend(["--format", "sarif"])
    elif output == "json":
        command.append("--json=stream")
    if files is not None:
        command.extend(["--", *files])
    else:
        command.extend(["--no-ignore", "hidden"])
        for glob in excludes:
            command.extend(["--globs", f"!{glob}"])
        command.append(".")
    return run_tool(command=command, root=root, capture_output=True)


def run_rule_tests(
    *, root: Path, sgconfig: Path, capture_output: bool
) -> subprocess.CompletedProcess[str]:
    return run_tool(
        command=[
            find_tool("ast-grep"),
            "test",
            "-c",
            str(sgconfig),
            "--skip-snapshot-tests",
        ],
        root=root,
        capture_output=capture_output,
    )


def run_inspection(
    *, root: Path, sgconfig: Path, enable_all: bool
) -> subprocess.CompletedProcess[str]:
    executable = find_tool("ast-grep")
    with tempfile.TemporaryDirectory(prefix="rulepack-inspect-") as empty:
        return run_tool(
            command=[
                executable,
                "scan",
                "-c",
                str(sgconfig),
                "--inspect",
                "entity",
                *(["--warning"] if enable_all else []),
                empty,
            ],
            root=root,
            capture_output=True,
        )
