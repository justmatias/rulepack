import json
import logging
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from rulepack.utils import limit_timeout

from .findings import accepts_scan_exit, parse_json_stream
from .inspection import parse_file_inspection, parse_inspection
from .outcome import (
    EngineError,
    InspectionOutcome,
    SarifScanResult,
    ScanOutcome,
    TextScanResult,
)
from .sarif import parse_sarif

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


# Windows fails a process launch past ~32k command-line characters (WinError 206),
# so a large selection is scanned in batches under this budget. The headroom
# covers the executable path, the merged config path and the fixed flags.
ARGV_CHAR_BUDGET = 24_000


def _file_batches(files: list[str]) -> Iterator[list[str]]:
    """Split `files` so each ast-grep command line stays under the OS limit."""
    batch: list[str] = []
    size = 0
    for file in files:
        if batch and size + len(file) + 1 > ARGV_CHAR_BUDGET:
            yield batch
            batch, size = [], 0
        batch.append(file)
        size += len(file) + 1
    if batch:
        yield batch


def _merge_sarif(documents: list[str]) -> str:
    """One SARIF document from per-batch ones: results merged into the first run."""
    logs = [json.loads(document) for document in documents if document.strip()]
    if not logs:
        return ""
    results = logs[0]["runs"][0].setdefault("results", [])
    for log in logs[1:]:
        results.extend(log["runs"][0].get("results", []))
    return json.dumps(logs[0])


def _merge_batches(
    *,
    command: list[str],
    completed: list[subprocess.CompletedProcess[str]],
    sarif: bool,
) -> subprocess.CompletedProcess[str]:
    """One scan from per-batch ones: outputs merged, an engine failure kept an error."""
    if any(
        not accepts_scan_exit(item.returncode, has_findings=bool(item.stdout.strip()))
        for item in completed
    ):
        # Findings before a batch's engine failure would be a partial success.
        stdout = ""
    elif sarif:
        stdout = _merge_sarif([item.stdout for item in completed])
    else:
        stdout = "".join(item.stdout for item in completed)
    return subprocess.CompletedProcess(
        args=command,
        returncode=max(item.returncode for item in completed),
        stdout=stdout,
        stderr="".join(item.stderr for item in completed),
    )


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
    batches = list(_file_batches(files))
    if len(batches) <= 1:
        return run_tool(command=[*command, "--", *files], root=root)
    completed = [
        run_tool(command=[*command, "--", *batch], root=root) for batch in batches
    ]
    return _merge_batches(command=command, completed=completed, sarif=output == "sarif")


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
            "--",
            *[str(path) for path in files],
        ],
        root=root,
    )
    return parse_file_inspection(completed)
