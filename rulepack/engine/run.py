import logging
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import Literal

from .findings import parse_json_stream
from .outcome import (
    EngineError,
    InspectionOutcome,
    SarifScanResult,
    ScanOutcome,
    TextScanResult,
)
from .sarif import parse_sarif

logger = logging.getLogger(__name__)

RULE_SEVERITY_LINE = re.compile(
    r"^sg: entity\|rule\|(?P<id>.+): finalSeverity=(?P<severity>\w+)$", re.MULTILINE
)
RULE_SUMMARY_LINE = re.compile(
    r"^sg: summary\|rule: effectiveRuleCount=(?P<count>\d+)\b", re.MULTILINE
)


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


def _tool_environment() -> dict[str, str] | None:
    """Prepend the interpreter prefix to PATH on Windows for VCRUNTIME140.dll."""
    if os.name != "nt":
        return None
    path = os.pathsep.join(
        part for part in (sys.base_prefix, os.environ.get("PATH")) if part
    )
    return {**os.environ, "PATH": path}


def run_tool(*, command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    try:
        return subprocess.run(
            command,
            cwd=root,
            env=_tool_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        raise OSError(f"failed to run '{command[0]}': {error}") from error


def _run_scan(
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
    return run_tool(command=command, root=root)


def run_text_scan(
    *,
    root: Path,
    sgconfig: Path,
    files: list[str] | None = None,
    excludes: tuple[str, ...] = (),
) -> TextScanResult:
    completed = _run_scan(
        root=root, sgconfig=sgconfig, files=files, excludes=excludes, output="text"
    )
    return TextScanResult(
        ok=completed.returncode == 0 and not completed.stdout.strip(),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def run_json_scan(
    *,
    root: Path,
    sgconfig: Path,
    files: list[str] | None = None,
    excludes: tuple[str, ...] = (),
) -> ScanOutcome:
    completed = _run_scan(
        root=root, sgconfig=sgconfig, files=files, excludes=excludes, output="json"
    )
    return parse_json_stream(completed)


def run_sarif_scan(
    *,
    root: Path,
    sgconfig: Path,
    files: list[str] | None = None,
    excludes: tuple[str, ...] = (),
) -> SarifScanResult:
    completed = _run_scan(
        root=root, sgconfig=sgconfig, files=files, excludes=excludes, output="sarif"
    )
    return SarifScanResult(
        outcome=parse_sarif(completed),
        document=completed.stdout,
        stderr=completed.stderr,
    )


def parse_inspection(completed: subprocess.CompletedProcess[str]) -> InspectionOutcome:
    """Parse `ast-grep scan --inspect entity` stderr into rule severities by ID."""
    if completed.returncode:
        message = completed.stderr.strip() or (
            f"ast-grep exited with code {completed.returncode}"
        )
        return EngineError(messages=[message])
    severities = {
        match["id"]: match["severity"].lower()
        for match in RULE_SEVERITY_LINE.finditer(completed.stderr)
    }
    summary = RULE_SUMMARY_LINE.search(completed.stderr)
    if summary is None or int(summary["count"]) != len(severities):
        message = (
            "unrecognized ast-grep --inspect output: expected one finalSeverity "
            "line per rule in its effectiveRuleCount summary; this ast-grep "
            f"version may be unsupported:\n{completed.stderr.strip()}"
        )
        return EngineError(messages=[message])
    return severities


def run_inspection(
    *, root: Path, sgconfig: Path, enable_all: bool
) -> InspectionOutcome:
    executable = find_tool("ast-grep")
    with tempfile.TemporaryDirectory(prefix="rulepack-inspect-") as empty:
        completed = run_tool(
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
        )
    return parse_inspection(completed)
