import subprocess
from pathlib import Path
from typing import Literal, assert_never

from pydantic import Field

from rulepack.adapters.runtime import batch_paths_for_argv
from rulepack.core.shared import StrictModel

from .findings import accepts_scan_exit, parse_json_stream
from .inspection import parse_file_inspection, strip_inspect_lines
from .outcome import EngineError, JsonScanFindings, JsonScanResult, TextScanResult
from .process import describe_exit, locate_tool, run_tool


class FullRootTarget(StrictModel):
    """Scan the whole root."""

    excludes: tuple[str, ...] = Field(description="Glob patterns left out of the scan.")


class FileListTarget(StrictModel):
    """Scan the listed files."""

    files: list[str] = Field(min_length=1, description="Relative paths to scan.")


class AstGrepScan(StrictModel):
    """One ast-grep scan invocation, batched when the file list exceeds OS limits."""

    root: Path = Field(description="Working directory for the ast-grep process.")
    sgconfig: Path = Field(description="Merged ast-grep configuration file.")
    target: FullRootTarget | FileListTarget = Field(description="What to scan.")

    @staticmethod
    def _merge_batches(
        completed: list[subprocess.CompletedProcess[str]],
    ) -> subprocess.CompletedProcess[str]:
        for item in completed:
            if not accepts_scan_exit(
                item.returncode, has_findings=bool(item.stdout.strip())
            ):
                return item
        return subprocess.CompletedProcess(
            args=completed[0].args,
            returncode=max(item.returncode for item in completed),
            stdout="".join(item.stdout for item in completed),
            stderr="".join(item.stderr for item in completed),
        )

    @staticmethod
    def _parse_batch_files(
        completed: list[subprocess.CompletedProcess[str]],
    ) -> set[Path] | None:
        """The files of all batches, None when any batch cannot say."""
        files: set[Path] = set()
        for item in completed:
            batch_files = parse_file_inspection(item)
            if batch_files is None:
                return None
            files |= batch_files
        return files

    def _run(
        self,
        *,
        output: Literal["text", "json"] = "text",
        inspect: bool = False,
    ) -> list[subprocess.CompletedProcess[str]]:
        """One completed process per argv batch."""
        command = [locate_tool("ast-grep"), "scan", "-c", str(self.sgconfig)]
        if inspect:
            command.extend(["--inspect", "entity"])
        if output == "json":
            command.append("--json=stream")
        match self.target:
            case FullRootTarget(excludes=excludes):
                command.extend(["--no-ignore", "hidden"])
                for glob in excludes:
                    command.extend(["--globs", f"!{glob}"])
                command.append(".")
                return [run_tool(command=command, root=self.root)]
            case FileListTarget(files=files):
                return [
                    run_tool(command=[*command, "--", *batch], root=self.root)
                    for batch in batch_paths_for_argv(files)
                ]
            case _ as unreachable:
                assert_never(unreachable)

    def run_text(self) -> TextScanResult:
        """ast-grep's own report, with the applicable files of a targeted scan."""
        inspect = isinstance(self.target, FileListTarget)
        batches = self._run(output="text", inspect=inspect)
        completed = self._merge_batches(batches)
        stderr = strip_inspect_lines(completed.stderr)
        has_output = bool(completed.stdout.strip())
        if not stderr.strip() and not accepts_scan_exit(
            completed.returncode, has_findings=has_output
        ):
            message = describe_exit(subcommand="scan", returncode=completed.returncode)
            stderr = f"{message}\n"
        return TextScanResult(
            ok=completed.returncode == 0 and not has_output,
            stdout=completed.stdout,
            stderr=stderr,
            files=self._parse_batch_files(batches) if inspect else None,
        )

    def run_json(self) -> JsonScanResult:
        """The parsed findings, with the applicable files of a targeted scan."""
        inspect = isinstance(self.target, FileListTarget)
        batches = self._run(output="json", inspect=inspect)
        completed = self._merge_batches(batches)
        outcome = parse_json_stream(
            subprocess.CompletedProcess(
                args=completed.args,
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=strip_inspect_lines(completed.stderr),
            )
        )
        match outcome:
            case EngineError():
                return outcome
            case list():
                files = self._parse_batch_files(batches) if inspect else None
                return JsonScanFindings(findings=outcome, files=files)
            case _ as unreachable:
                assert_never(unreachable)
