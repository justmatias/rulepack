import logging
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import Literal

from rulepack.utils import limit_timeout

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
FILE_RULES_LINE = re.compile(
    r"sg: entity\|file\|(?P<path>.+): language=[^,]+,appliedRuleCount=(?P<count>\d+)"
)
FILE_SUMMARY_LINE = re.compile(r"^sg: summary\|file: ", re.MULTILINE)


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


def run_tool(*, command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    logger.debug("run: %s", " ".join(command))
    try:
        return subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=limit_timeout(None),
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
        return EngineError(messages=[completed.stderr.strip()])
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


def parse_file_inspection(
    completed: subprocess.CompletedProcess[str],
) -> set[Path] | EngineError:
    """Parse `ast-grep scan --inspect entity` stderr into the files a rule applies to.

    A scan with findings exits nonzero, so success is the file summary line.
    A file in no known language gets no file line, so the rule lines show
    that the trace format is still the one parsed here.
    """
    stderr = completed.stderr
    if FILE_SUMMARY_LINE.search(stderr) is None:
        return EngineError(messages=[stderr.strip()])
    file_lines = [
        line for line in stderr.splitlines() if line.startswith("sg: entity|file|")
    ]
    matches = [FILE_RULES_LINE.fullmatch(line) for line in file_lines]
    if RULE_SEVERITY_LINE.search(stderr) is None or None in matches:
        message = (
            "unrecognized ast-grep --inspect output: expected entity rule and "
            "file lines; this ast-grep version may be unsupported:\n"
            f"{stderr.strip()}"
        )
        return EngineError(messages=[message])
    return {Path(match["path"]) for match in matches if match and int(match["count"])}


def run_file_inspection(
    *, root: Path, sgconfig: Path, files: list[Path]
) -> set[Path] | EngineError:
    """The files ast-grep applies at least one rule in `sgconfig` to."""
    completed = run_tool(
        command=[
            find_tool("ast-grep"),
            "scan",
            "-c",
            str(sgconfig),
            "--inspect",
            "entity",
            "--json=stream",
            *[str(path) for path in files],
        ],
        root=root,
    )
    return parse_file_inspection(completed)
