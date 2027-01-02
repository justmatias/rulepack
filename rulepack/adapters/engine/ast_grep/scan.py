import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, assert_never

from rulepack.adapters.runtime import batch_paths_for_argv
from rulepack.core.models.lint import (
    EngineError,
    FileListTarget,
    FullRootTarget,
    InspectionOutcome,
    JsonScanFindings,
    JsonScanResult,
    ScanTarget,
    TextScanResult,
)
from rulepack.core.ports import PreparedScanner

from .findings import accepts_scan_exit, parse_json_stream
from .inspection import (
    parse_file_inspection,
    run_inspection,
    strip_inspect_lines,
)
from .process import describe_exit, locate_tool, run_tool


@dataclass(frozen=True, slots=True)
class AstGrepPreparedScanner(PreparedScanner):
    root: Path
    sgconfig: Path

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
        files: set[Path] = set()
        for item in completed:
            batch_files = parse_file_inspection(item)
            if batch_files is None:
                return None
            files |= batch_files
        return files

    def _run(
        self, *, target: ScanTarget, output: Literal["text", "json"], inspect: bool
    ) -> list[subprocess.CompletedProcess[str]]:
        command = [locate_tool("ast-grep"), "scan", "-c", str(self.sgconfig)]
        if inspect:
            command.extend(["--inspect", "entity"])
        if output == "json":
            command.append("--json=stream")
        match target:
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

    def scan_text(self, target: ScanTarget) -> TextScanResult:
        inspect = isinstance(target, FileListTarget)
        batches = self._run(target=target, output="text", inspect=inspect)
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

    def scan_json(self, target: ScanTarget) -> JsonScanResult:
        inspect = isinstance(target, FileListTarget)
        batches = self._run(target=target, output="json", inspect=inspect)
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

    def inspect(self) -> InspectionOutcome:
        return run_inspection(root=self.root, sgconfig=self.sgconfig, enable_all=False)
