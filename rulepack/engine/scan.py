import json
import subprocess
from pathlib import Path
from typing import Literal

from .findings import accepts_scan_exit, parse_json_stream
from .outcome import SarifScanResult, ScanOutcome, TextScanResult
from .process import find_tool, run_tool
from .sarif import parse_sarif

# Windows fails a process launch past ~32k command-line characters (WinError 206).
ARGV_CHAR_BUDGET = 24_000


def _file_batches(files: list[str]) -> list[list[str]]:
    batches: list[list[str]] = [[]]
    size = 0
    for file in files:
        if batches[-1] and size + len(file) + 1 > ARGV_CHAR_BUDGET:
            batches.append([])
            size = 0
        batches[-1].append(file)
        size += len(file) + 1
    return batches


def _merge_sarif(documents: list[str]) -> str:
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
    if any(
        not accepts_scan_exit(item.returncode, has_findings=bool(item.stdout.strip()))
        for item in completed
    ):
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
    batches = _file_batches(files)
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
