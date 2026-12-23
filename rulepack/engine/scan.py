import subprocess
from pathlib import Path
from typing import Literal

from pydantic import Field

from rulepack.utils import StrictModel

from .findings import accepts_scan_exit, parse_json_stream
from .inspection import parse_file_inspection, strip_inspect_lines
from .outcome import EngineError, JsonScanResult, TextScanResult
from .process import locate_tool, run_tool

# Windows fails a process launch past ~32k command-line characters (WinError 206).
ARGV_CHAR_BUDGET = 24_000


class AstGrepScan(StrictModel):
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
    def _merge_batches(
        *,
        command: list[str],
        completed: list[subprocess.CompletedProcess[str]],
    ) -> subprocess.CompletedProcess[str]:
        if any(
            not accepts_scan_exit(
                item.returncode, has_findings=bool(item.stdout.strip())
            )
            for item in completed
        ):
            stdout = ""
        else:
            stdout = "".join(item.stdout for item in completed)
        return subprocess.CompletedProcess(
            args=command,
            returncode=max(item.returncode for item in completed),
            stdout=stdout,
            stderr="".join(item.stderr for item in completed),
        )

    def _run(
        self,
        *,
        output: Literal["text", "json"] = "text",
        inspect: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        command = [locate_tool("ast-grep"), "scan", "-c", str(self.sgconfig)]
        if inspect:
            command.extend(["--inspect", "entity"])
        if output == "json":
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
        return self._merge_batches(command=command, completed=completed)

    def run_text(self) -> TextScanResult:
        """ast-grep's own report, with the applicable files of a targeted scan."""
        inspect = self.files is not None
        completed = self._run(output="text", inspect=inspect)
        return TextScanResult(
            ok=completed.returncode == 0 and not completed.stdout.strip(),
            stdout=completed.stdout,
            stderr=strip_inspect_lines(completed.stderr),
            files=parse_file_inspection(completed) if inspect else None,
        )

    def run_json(self) -> JsonScanResult:
        """The parsed findings, with the applicable files of a targeted scan."""
        inspect = self.files is not None
        completed = self._run(output="json", inspect=inspect)
        outcome = parse_json_stream(
            subprocess.CompletedProcess(
                args=completed.args,
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=strip_inspect_lines(completed.stderr),
            )
        )
        if not inspect or isinstance(outcome, EngineError):
            return JsonScanResult(outcome=outcome)
        return JsonScanResult(outcome=outcome, files=parse_file_inspection(completed))
