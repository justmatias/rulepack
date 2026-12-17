import codecs
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, Field

from rulepack.engine import Finding

from .state import normalize_file_key

HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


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
        file_ranges = self.ranges.get(path)
        if not file_ranges:
            return False
        start = finding.line
        end = finding.end_line or finding.line
        return any(
            range_start <= end and start <= range_end
            for range_start, range_end in file_ranges
        )


def decode_diff_path(header_path: str) -> str:
    """Undo Git's quoting of a `+++` path and drop the tab it adds after spaces."""
    path = header_path.removesuffix("	")
    if not (len(path) > 1 and path.startswith('"') and path.endswith('"')):
        return path
    unescaped, _ = codecs.escape_decode(path[1:-1].encode())
    return unescaped.decode("utf-8", errors="replace")


def parse_diff_ranges(
    diff_text: str, *, root: Path
) -> dict[str, list[tuple[int, int]]]:
    """Parse unified diff (`-U0`) output into inclusive `(start, end)` line ranges per file."""
    ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            path = decode_diff_path(line[4:])
            current_file = (
                normalize_file_key(path[2:], root=root)
                if path.startswith("b/")
                else None
            )
            continue
        if current_file is None or not line.startswith("@@ "):
            continue
        match = HUNK_HEADER_RE.match(line)
        if not match:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        if count > 0:
            ranges[current_file].append((start, start + count - 1))
    return dict(ranges)


def _run_git(
    root: Path, *arguments: str, timeout: float
) -> subprocess.CompletedProcess[bytes] | None:
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=root,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def collect_changed_lines(
    *, root: Path, files: set[str], timeout: float
) -> ChangedLines:
    """Collect uncommitted changed line ranges relative to HEAD and untracked files."""
    if not files:
        return ChangedLines(available=True)
    head = _run_git(root, "rev-parse", "--verify", "--quiet", "HEAD", timeout=timeout)
    if head is None or head.returncode != 0:
        return ChangedLines(available=False)

    sorted_files = sorted(files)
    untracked_result = _run_git(
        root,
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
        "--",
        *sorted_files,
        timeout=timeout,
    )
    if untracked_result is None or untracked_result.returncode != 0:
        return ChangedLines(available=False)
    untracked = {
        normalize_file_key(os.fsdecode(name), root=root)
        for name in untracked_result.stdout.split(b"\0")
        if name
    }

    diff_result = _run_git(
        root,
        "-c",
        "core.quotepath=false",
        "diff",
        "-U0",
        "--no-color",
        "--no-renames",
        "--relative",
        "HEAD",
        "--",
        *sorted_files,
        timeout=timeout,
    )
    if diff_result is None or diff_result.returncode != 0:
        return ChangedLines(available=False)
    diff_text = diff_result.stdout.decode("utf-8", errors="replace")
    return ChangedLines(
        available=True,
        untracked=untracked,
        ranges=parse_diff_ranges(diff_text, root=root),
    )
