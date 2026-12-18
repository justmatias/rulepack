import json
import logging
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Iterator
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
            check=False,
        )
    except OSError as error:
        raise OSError(f"failed to run '{command[0]}': {error}") from error


# Windows fails a process launch with WinError 206 past ~32k characters of
# command line, so a large changed-file selection is scanned in batches. The
# budget leaves room for the interpreter path and the fixed arguments.
ARGV_CHAR_BUDGET = 24_000


def _file_batches(
    *, executable: str, sgconfig: Path, files: list[str]
) -> Iterator[list[str]]:
    """Split `files` so each ast-grep command line stays under the OS limit."""
    base = len(executable) + len(str(sgconfig)) + len("scan -c --json=stream --") + 32
    batch: list[str] = []
    size = base
    for file in files:
        cost = len(file) + 1
        if batch and size + cost > ARGV_CHAR_BUDGET:
            yield batch
            batch, size = [], base
        batch.append(file)
        size += cost
    if batch:
        yield batch


def _merge_sarif(documents: list[str]) -> str:
    """One SARIF document from per-batch ones: results merged into the first run."""
    logs = [json.loads(document) for document in documents if document.strip()]
    if not logs:
        return documents[0] if documents else ""
    base = logs[0]
    for run in base.get("runs", []):
        for extra in logs[1:]:
            for extra_run in extra.get("runs", []):
                run.setdefault("results", []).extend(extra_run.get("results", []))
    return json.dumps(base)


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
    if files is None:
        command.extend(["--no-ignore", "hidden"])
        for glob in excludes:
            command.extend(["--globs", f"!{glob}"])
        command.append(".")
        return run_tool(command=command, root=root)
    batches = list(_file_batches(executable=command[0], sgconfig=sgconfig, files=files))
    if len(batches) <= 1:
        return run_tool(command=[*command, "--", *files], root=root)
    completed = [
        run_tool(command=[*command, "--", *batch], root=root) for batch in batches
    ]
    returncodes = [item.returncode for item in completed]
    return subprocess.CompletedProcess(
        args=command,
        returncode=max(returncodes),
        stdout=(
            _merge_sarif([item.stdout for item in completed])
            if output == "sarif"
            else "".join(item.stdout for item in completed)
        ),
        stderr="".join(item.stderr for item in completed),
    )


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
