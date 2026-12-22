import json
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .findings import accepts_scan_exit, parse_json_stream
from .outcome import SarifScanResult, ScanOutcome, TextScanResult
from .process import find_tool, run_tool
from .sarif import parse_sarif

# Windows fails a process launch past ~32k command-line characters (WinError 206).
ARGV_CHAR_BUDGET = 24_000


class AstGrepScan(BaseModel):
    """One ast-grep scan invocation, batched when the file list exceeds OS limits."""

    root: Path = Field(description="Working directory for the ast-grep process.")
    sgconfig: Path = Field(description="Merged ast-grep configuration file.")
    files: list[str] | None = Field(
        default=None,
        description="Relative paths to scan, or None to scan the whole root.",
    )
    excludes: tuple[str, ...] = Field(
        default=(),
        description="Glob patterns excluded when scanning the whole root.",
    )

    @staticmethod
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

    @staticmethod
    def _merge_sarif(documents: list[str]) -> str:
        logs = [json.loads(document) for document in documents if document.strip()]
        if not logs:
            return ""
        results = logs[0]["runs"][0].setdefault("results", [])
        for log in logs[1:]:
            results.extend(log["runs"][0].get("results", []))
        return json.dumps(logs[0])

    def _merge_batches(
        self,
        *,
        command: list[str],
        completed: list[subprocess.CompletedProcess[str]],
        sarif: bool,
    ) -> subprocess.CompletedProcess[str]:
        if any(
            not accepts_scan_exit(
                item.returncode, has_findings=bool(item.stdout.strip())
            )
            for item in completed
        ):
            stdout = ""
        elif sarif:
            stdout = self._merge_sarif([item.stdout for item in completed])
        else:
            stdout = "".join(item.stdout for item in completed)
        return subprocess.CompletedProcess(
            args=command,
            returncode=max(item.returncode for item in completed),
            stdout=stdout,
            stderr="".join(item.stderr for item in completed),
        )

    def _run(
        self, *, output: Literal["text", "json", "sarif"] = "text"
    ) -> subprocess.CompletedProcess[str]:
        command = [find_tool("ast-grep"), "scan", "-c", str(self.sgconfig)]
        if output == "sarif":
            command.extend(["--format", "sarif"])
        elif output == "json":
            command.append("--json=stream")
        if self.files is None:
            command.extend(["--no-ignore", "hidden"])
            for glob in self.excludes:
                command.extend(["--globs", f"!{glob}"])
            command.append(".")
            return run_tool(command=command, root=self.root)
        batches = self._file_batches(self.files)
        if len(batches) <= 1:
            return run_tool(command=[*command, "--", *self.files], root=self.root)
        completed = [
            run_tool(command=[*command, "--", *batch], root=self.root)
            for batch in batches
        ]
        return self._merge_batches(
            command=command, completed=completed, sarif=output == "sarif"
        )

    def run_text(self) -> TextScanResult:
        completed = self._run(output="text")
        return TextScanResult(
            ok=completed.returncode == 0 and not completed.stdout.strip(),
            stdout=completed.stdout,
            stderr=completed.stderr,
        )

    def run_json(self) -> ScanOutcome:
        return parse_json_stream(self._run(output="json"))

    def run_sarif(self) -> SarifScanResult:
        completed = self._run(output="sarif")
        return SarifScanResult(
            outcome=parse_sarif(completed),
            document=completed.stdout,
            stderr=completed.stderr,
        )
