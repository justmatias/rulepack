import codecs
import os
import re
from collections import defaultdict
from pathlib import Path

from pydantic import Field

from rulepack.engine import Finding
from rulepack.lint.models import StepResult
from rulepack.utils import StrictModel, batch_paths_for_argv, normalize_file_key

from .git import read_git_output

HUNK_HEADER_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class ChangedLines(StrictModel):
    """Changed line ranges of a project relative to a base commit."""

    untracked: set[str] = Field(
        default_factory=set,
        description="Normalized relative paths of untracked files (all lines changed).",
    )
    ranges: dict[str, list[tuple[int, int]]] = Field(
        default_factory=dict,
        description="Normalized relative path to inclusive (start, end) changed line ranges.",
    )

    def touches(self, finding: Finding, *, root: Path) -> bool:
        """True when the finding overlaps a changed line or is in an untracked file."""
        path = normalize_file_key(finding.file or "", root=root)
        if path in self.untracked:
            return True
        start = finding.line
        end = finding.end_line or start
        return any(
            range_start <= end and start <= range_end
            for range_start, range_end in self.ranges.get(path, [])
        )

    def keep_touched[Scan: StepResult](self, scan: Scan, *, root: Path) -> Scan:
        """Return the scan without the findings that no change touches."""
        findings = [
            finding for finding in scan.findings if self.touches(finding, root=root)
        ]
        return scan.model_copy(update={"ok": not findings, "findings": findings})


def read_changed_lines(
    *, root: Path, files: set[str], base: str = "HEAD"
) -> ChangedLines:
    """Read the changed line ranges of `files` relative to `base`, and untracked files.

    Raises `LintError` when Git fails, including outside a repository and before
    the first commit, and `subprocess.TimeoutExpired` when it times out.
    """
    if not files:
        return ChangedLines()
    untracked: set[str] = set()
    ranges: dict[str, list[tuple[int, int]]] = {}
    for batch in batch_paths_for_argv(sorted(files)):
        pathspec = ["--", *batch]
        diff = read_git_output(
            root,
            "--literal-pathspecs",
            "-c",
            "core.quotepath=false",
            "diff",
            "-U0",
            "--text",
            "--inter-hunk-context=0",
            "--no-color",
            "--no-ext-diff",
            "--no-renames",
            "--no-textconv",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--relative",
            base,
            *pathspec,
        )
        names = read_git_output(
            root, "--literal-pathspecs", "ls-files", "--others", "-z", *pathspec
        )
        untracked.update(
            normalize_file_key(os.fsdecode(name), root=root)
            for name in names.split(b"\0")
            if name
        )
        ranges.update(
            parse_diff_ranges(diff.decode("utf-8", errors="replace"), root=root)
        )
    return ChangedLines(untracked=untracked, ranges=ranges)


def parse_diff_ranges(
    diff_text: str, *, root: Path
) -> dict[str, list[tuple[int, int]]]:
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
            path = decode_diff_path(line[4:])
            current_file = (
                normalize_file_key(path[2:], root=root)
                if path.startswith("b/")
                else None
            )
            continue
        if current_file is None or not line.startswith("@@ "):
            continue
        match = HUNK_HEADER_PATTERN.match(line)
        if not match:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        end = start + count - 1 if count > 0 else start + 1
        ranges[current_file].append((start, end))
    return dict(ranges)


def decode_diff_path(header_path: str) -> str:
    """Undo Git's quoting of a `+++` path and drop the tab it adds after spaces."""
    path = header_path.removesuffix("\t")
    if not (len(path) > 1 and path.startswith('"') and path.endswith('"')):
        return path
    unescaped, _ = codecs.escape_decode(path[1:-1].encode())
    return unescaped.decode("utf-8", errors="replace")
