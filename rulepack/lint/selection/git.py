import os
import subprocess
from pathlib import Path

from rulepack.core.models.lint import ChangedSelection, EmptySelection
from rulepack.lint.models import LintError
from rulepack.utils import run_git_process


def run_git(
    root: Path, *arguments: str, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    try:
        return run_git_process(*arguments, cwd=root, stdin=stdin)
    except OSError as error:
        raise LintError(f"failed to run git {' '.join(arguments)}: {error}") from error


def read_git_output(root: Path, *arguments: str) -> bytes:
    completed = run_git(root, *arguments)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise LintError(f"git {' '.join(arguments)} failed: {message}")
    return completed.stdout


def read_git_paths(root: Path, command: str, *arguments: str) -> list[str]:
    output = read_git_output(root, command, "-z", *arguments)
    return [os.fsdecode(name) for name in output.split(b"\0") if name]


def ref_exists(root: Path, ref: str) -> bool:
    completed = run_git(
        root,
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        f"{ref}^{{commit}}",
    )
    return completed.returncode == 0


# origin/HEAD names the remote's default branch when the clone recorded it.
DEFAULT_BASE_REFS = ("origin/HEAD", "origin/main", "main")


def find_default_base_ref(root: Path) -> str | None:
    """The first of `DEFAULT_BASE_REFS` that exists, probed by one git process."""
    queries = "".join(f"{ref}^{{commit}}\n" for ref in DEFAULT_BASE_REFS)
    completed = run_git(root, "cat-file", "--batch-check", stdin=queries.encode())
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


def find_head(root: Path) -> str | None:
    """HEAD, or None before the first commit."""
    return "HEAD" if ref_exists(root, "HEAD") else None


def find_merge_base(root: Path, base_ref: str) -> str | None:
    completed = run_git(root, "merge-base", "--", base_ref, "HEAD")
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("ascii").strip()


def resolve_explicit_base(root: Path, base_ref: str) -> str:
    if not ref_exists(root, base_ref):
        raise LintError(
            f"base ref {base_ref!r} does not exist. Fetch it first "
            "(CI: actions/checkout with fetch-depth: 0)."
        )
    if (merge_base := find_merge_base(root, base_ref)) is None:
        raise LintError(
            f"no merge base between {base_ref!r} and HEAD (shallow clone?)."
        )
    return merge_base


def resolve_default_base(root: Path) -> str | None:
    """The merge base with the default base ref, else HEAD."""
    base_ref = find_default_base_ref(root)
    if base_ref is not None and (merge_base := find_merge_base(root, base_ref)):
        return merge_base
    return find_head(root)


def resolve_diff_base(
    *, root: Path, base_ref: str | None, uncommitted: bool
) -> str | None:
    """The commit to compare with, or None before the first commit."""
    if uncommitted:
        return find_head(root)
    if base_ref is not None:
        return resolve_explicit_base(root, base_ref)
    return resolve_default_base(root)


def list_changed_files(
    *, root: Path, base_ref: str | None = None, uncommitted: bool = False
) -> EmptySelection | ChangedSelection:
    """Changed files under `root`, and the commit they were compared with.

    Committed changes since the merge base with the base ref, uncommitted
    changes, and untracked files. Without an explicit base, the base is the
    first of `DEFAULT_BASE_REFS` that exists. If it has no merge base,
    compare against HEAD (or include staged files before the first commit).
    An explicit base must resolve. With `uncommitted`, no base ref is compared:
    only uncommitted changes and untracked files are listed.
    """
    diff_base = resolve_diff_base(root=root, base_ref=base_ref, uncommitted=uncommitted)
    names = read_git_paths(
        root,
        "diff",
        "--relative",
        "--name-only",
        "--diff-filter=ACMRT",
        diff_base or "--cached",
        "--",
    )
    names += read_git_paths(root, "ls-files", "--others", "--exclude-standard")
    paths = sorted(
        path
        for name in names
        if not (path := root / name).is_symlink() and path.is_file()
    )
    if not paths:
        return EmptySelection()
    return ChangedSelection(files=paths, diff_base=diff_base)
