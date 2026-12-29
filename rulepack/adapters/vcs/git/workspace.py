import codecs
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from rulepack.adapters.runtime import batch_paths_for_argv
from rulepack.core.errors import DeadlineExceededError, LintError
from rulepack.core.models.lint import ChangedLines, ChangedSelection, EmptySelection
from rulepack.core.ports import DEFAULT_BASE_REFS, WorkspaceVcs
from rulepack.core.shared import normalize_file_key

from .process import run_git_process

HUNK_HEADER_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class GitWorkspaceAdapter(WorkspaceVcs):
    def list_changed_files(
        self, *, root: Path, base_ref: str | None = None, uncommitted: bool = False
    ) -> EmptySelection | ChangedSelection:
        diff_base = self._resolve_diff_base(
            root=root, base_ref=base_ref, uncommitted=uncommitted
        )
        names = self._read_git_paths(
            root,
            "diff",
            "--relative",
            "--name-only",
            "--diff-filter=ACMRT",
            diff_base or "--cached",
            "--",
        )
        names += self._read_git_paths(
            root, "ls-files", "--others", "--exclude-standard"
        )
        paths = sorted(
            path
            for name in names
            if not (path := root / name).is_symlink() and path.is_file()
        )
        if not paths:
            return EmptySelection()
        return ChangedSelection(files=paths, diff_base=diff_base)

    def read_changed_lines(
        self, *, root: Path, files: set[str], base: str = "HEAD"
    ) -> ChangedLines:
        if not files:
            return ChangedLines()
        untracked: set[str] = set()
        ranges: dict[str, list[tuple[int, int]]] = {}
        for batch in batch_paths_for_argv(sorted(files)):
            pathspec = ["--", *batch]
            diff = self._read_git_output(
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
            names = self._read_git_output(
                root, "--literal-pathspecs", "ls-files", "--others", "-z", *pathspec
            )
            untracked.update(
                normalize_file_key(os.fsdecode(name), root=root)
                for name in names.split(b"\0")
                if name
            )
            ranges.update(
                self.parse_diff_ranges(
                    diff.decode("utf-8", errors="replace"), root=root
                )
            )
        return ChangedLines(untracked=untracked, ranges=ranges)

    @classmethod
    def parse_diff_ranges(
        cls, diff_text: str, *, root: Path
    ) -> dict[str, list[tuple[int, int]]]:
        """Parse unified diff (`-U0`) output into inclusive `(start, end)` line ranges per file.

        A hunk that only deletes lines (`+start,0`) marks lines `start` and
        `start + 1`, the two lines the deletion joined.
        """
        ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
        current_file: str | None = None
        for line in diff_text.split("\n"):
            if line.startswith("diff --git "):
                current_file = None
                continue
            if current_file is None and line.startswith("+++ "):
                path = cls._decode_diff_path(line[4:])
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

    @staticmethod
    def _decode_diff_path(header_path: str) -> str:
        """Undo Git's quoting of a `+++` path and drop the tab it adds after spaces."""
        path = header_path.removesuffix("\t")
        if not (len(path) > 1 and path.startswith('"') and path.endswith('"')):
            return path
        unescaped, _ = codecs.escape_decode(path[1:-1].encode())
        return unescaped.decode("utf-8", errors="replace")

    def _resolve_diff_base(
        self, *, root: Path, base_ref: str | None, uncommitted: bool
    ) -> str | None:
        """The commit to compare with, or None before the first commit."""
        if uncommitted:
            return self._find_head(root)
        if base_ref is not None:
            return self._resolve_explicit_base(root, base_ref)
        return self._resolve_default_base(root)

    def _resolve_explicit_base(self, root: Path, base_ref: str) -> str:
        if not self._ref_exists(root, base_ref):
            raise LintError(
                f"base ref {base_ref!r} does not exist. Fetch it first "
                "(CI: actions/checkout with fetch-depth: 0)."
            )
        if (merge_base := self._find_merge_base(root, base_ref)) is None:
            raise LintError(
                f"no merge base between {base_ref!r} and HEAD (shallow clone?)."
            )
        return merge_base

    def _resolve_default_base(self, root: Path) -> str | None:
        """The merge base with the default base ref, else HEAD."""
        base_ref = self._find_default_base_ref(root)
        if base_ref is not None and (
            merge_base := self._find_merge_base(root, base_ref)
        ):
            return merge_base
        return self._find_head(root)

    def _find_default_base_ref(self, root: Path) -> str | None:
        """The first of `DEFAULT_BASE_REFS` that exists, probed by one git process."""
        queries = "".join(f"{ref}^{{commit}}\n" for ref in DEFAULT_BASE_REFS)
        completed = self._run_git(
            root, "cat-file", "--batch-check", stdin=queries.encode()
        )
        # git writes no lines outside a repository, where no ref exists.
        lines = completed.stdout.splitlines()
        return next(
            (
                ref
                for ref, line in zip(DEFAULT_BASE_REFS, lines, strict=False)
                if not line.endswith(b" missing")
            ),
            None,
        )

    def _find_head(self, root: Path) -> str | None:
        """HEAD, or None before the first commit."""
        return "HEAD" if self._ref_exists(root, "HEAD") else None

    def _find_merge_base(self, root: Path, base_ref: str) -> str | None:
        completed = self._run_git(root, "merge-base", "--", base_ref, "HEAD")
        if completed.returncode != 0:
            return None
        return completed.stdout.decode("ascii").strip()

    def _ref_exists(self, root: Path, ref: str) -> bool:
        completed = self._run_git(
            root,
            "rev-parse",
            "--verify",
            "--quiet",
            "--end-of-options",
            f"{ref}^{{commit}}",
        )
        return completed.returncode == 0

    def _read_git_paths(self, root: Path, command: str, *arguments: str) -> list[str]:
        output = self._read_git_output(root, command, "-z", *arguments)
        return [os.fsdecode(name) for name in output.split(b"\0") if name]

    def _read_git_output(self, root: Path, *arguments: str) -> bytes:
        completed = self._run_git(root, *arguments)
        if completed.returncode != 0:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            raise LintError(f"git {' '.join(arguments)} failed: {message}")
        return completed.stdout

    @staticmethod
    def _run_git(
        root: Path, *arguments: str, stdin: bytes | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        try:
            return run_git_process(*arguments, cwd=root, stdin=stdin)
        except subprocess.TimeoutExpired as error:
            raise DeadlineExceededError(str(error)) from error
        except OSError as error:
            raise LintError(
                f"failed to run git {' '.join(arguments)}: {error}"
            ) from error
