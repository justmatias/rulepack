import codecs
import math
import os
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import ClassVar

from pydantic import BaseModel, Field

from rulepack.engine import Finding
from rulepack.lint import StepResult

from .state import normalize_file_key


class ChangedLines(BaseModel):
    """Uncommitted changed line ranges relative to HEAD for a project."""

    available: bool = Field(
        description="False when git diff could not be computed (fallback to all findings)."
    )
    untracked: set[str] = Field(
        default_factory=set,
        description="Normalized relative paths of untracked files (all lines attributable).",
    )
    ranges: dict[str, list[tuple[int, int]]] = Field(
        default_factory=dict,
        description="Normalized relative path to inclusive (start, end) changed line ranges.",
    )

    def is_attributable(self, finding: Finding, *, root: Path) -> bool:
        """True when the finding overlaps uncommitted changes or attribution is unavailable."""
        if not self.available:
            return True
        path = normalize_file_key(finding.file or "", root=root)
        if path in self.untracked:
            return True
        start = finding.line
        end = finding.end_line or start
        return any(
            range_start <= end and start <= range_end
            for range_start, range_end in self.ranges.get(path, [])
        )

    def keep_attributable[Scan: StepResult](self, scan: Scan, *, root: Path) -> Scan:
        """Return the scan without the findings that no uncommitted change touches."""
        findings = [
            finding
            for finding in scan.findings
            if self.is_attributable(finding, root=root)
        ]
        return scan.model_copy(update={"ok": not findings, "findings": findings})


@dataclass(kw_only=True, eq=False)
class GitChangeCollector:
    """Read the uncommitted changes in a project within the hook deadline."""

    HUNK_HEADER_PATTERN: ClassVar[re.Pattern[str]] = re.compile(
        r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@"
    )
    root: Path
    deadline: float

    def collect_changed_lines(self, files: set[str]) -> ChangedLines:
        """Collect uncommitted changed line ranges relative to HEAD and untracked files.

        All Git calls share the monotonic deadline. Attribution is unavailable when Git
        fails or times out, including outside a repository and before the first commit.
        """
        if not files:
            return ChangedLines(available=True)
        pathspec = ["--", *sorted(files)]
        diff = self._read_git_output(
            "-c",
            "core.quotepath=false",
            "diff",
            "-U0",
            "--inter-hunk-context=0",
            "--no-color",
            "--no-ext-diff",
            "--no-renames",
            "--no-textconv",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--relative",
            "HEAD",
            *pathspec,
        )
        if diff is None:
            return ChangedLines(available=False)
        untracked = self._read_git_output("ls-files", "--others", "-z", *pathspec)
        if untracked is None:
            return ChangedLines(available=False)
        return ChangedLines(
            available=True,
            untracked={
                normalize_file_key(os.fsdecode(name), root=self.root)
                for name in untracked.split(b"\0")
                if name
            },
            ranges=self.parse_diff_ranges(diff.decode("utf-8", errors="replace")),
        )

    def parse_diff_ranges(self, diff_text: str) -> dict[str, list[tuple[int, int]]]:
        """Parse unified diff (`-U0`) output into inclusive `(start, end)` line ranges per file.

        A hunk that only deletes lines (`+start,0`) marks lines `start` and `start + 1`,
        the two lines the deletion joined.
        """
        ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
        current_file: str | None = None
        for line in diff_text.split("\n"):
            if line.startswith("diff --git "):
                current_file = None
                continue
            if current_file is None and line.startswith("+++ "):
                path = self._decode_diff_path(line[4:])
                current_file = (
                    normalize_file_key(path[2:], root=self.root)
                    if path.startswith("b/")
                    else None
                )
                continue
            if current_file is None or not line.startswith("@@ "):
                continue
            match = self.HUNK_HEADER_PATTERN.match(line)
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            end = start + count - 1 if count > 0 else start + 1
            ranges[current_file].append((start, end))
        return dict(ranges)

    @staticmethod
    def _decode_diff_path(header_path: str) -> str:
        """Undo Git's quoting of a `+++` path and drop the tab it adds after spaces."""
        path = header_path.removesuffix("\t")
        if not (len(path) > 1 and path.startswith('"') and path.endswith('"')):
            return path
        unescaped, _ = codecs.escape_decode(path[1:-1].encode())
        return unescaped.decode("utf-8", errors="replace")

    def _read_git_output(self, *arguments: str) -> bytes | None:
        """Run git and return its stdout, or None when it fails or passes `deadline`."""
        timeout = None
        if self.deadline != math.inf:
            timeout = self.deadline - monotonic()
            if timeout <= 0:
                return None
        try:
            completed = subprocess.run(
                ["git", "--literal-pathspecs", *arguments],
                cwd=self.root,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return completed.stdout if completed.returncode == 0 else None
