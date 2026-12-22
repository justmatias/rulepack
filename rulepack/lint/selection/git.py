import os
import re
import subprocess
from pathlib import Path

from rulepack.errors import OperationalError
from rulepack.utils import limit_timeout

_COMMIT_ID_PATTERN = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class ChangedFilesError(OperationalError):
    pass


def run_git(
    root: Path, *arguments: str, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=root,
            capture_output=True,
            input=stdin,
            check=False,
            timeout=limit_timeout(None),
        )
    except OSError as error:
        raise ChangedFilesError(
            f"failed to run git {' '.join(arguments)}: {error}"
        ) from error


def read_git_output(root: Path, *arguments: str) -> bytes:
    completed = run_git(root, *arguments)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ChangedFilesError(f"git {' '.join(arguments)} failed: {message}")
    return completed.stdout


def read_git_paths(root: Path, command: str, *arguments: str) -> list[str]:
    output = read_git_output(root, command, "-z", *arguments)
    return [os.fsdecode(name) for name in output.split(b"\0") if name]


def refs_exist(root: Path, refs: list[str]) -> set[str]:
    """The refs that resolve to a commit, resolved by a single git process."""
    if not refs or any("\n" in ref or "\r" in ref for ref in refs):
        return set()
    queries = [f"{ref}^{{commit}}" for ref in refs]
    completed = run_git(
        root,
        "cat-file",
        "--batch-check=%(objectname)",
        stdin=b"".join(os.fsencode(f"{query}\n") for query in queries),
    )
    if completed.returncode != 0:
        return set()
    lines = completed.stdout.decode("ascii", errors="replace").splitlines()
    if len(lines) != len(queries):
        return set()
    return {
        ref
        for ref, line in zip(refs, lines, strict=True)
        if _COMMIT_ID_PATTERN.fullmatch(line)
    }


# origin/HEAD names the remote's default branch when the clone recorded it.
DEFAULT_BASE_REFS = ("origin/HEAD", "origin/main", "main")


def resolve_base_ref(*, root: Path, explicit: str | None) -> tuple[str | None, bool]:
    """The base ref, and whether HEAD resolves, from one git ref probe."""
    if explicit is not None:
        if explicit not in refs_exist(root, [explicit]):
            raise ChangedFilesError(
                f"base ref '{explicit}' does not exist. Fetch it first "
                "(CI: actions/checkout with fetch-depth: 0)."
            )
        return explicit, False
    existing = refs_exist(root, [*DEFAULT_BASE_REFS, "HEAD"])
    base_ref = next(
        (candidate for candidate in DEFAULT_BASE_REFS if candidate in existing),
        None,
    )
    return base_ref, "HEAD" in existing


def resolve_diff_base(
    *, root: Path, base_ref: str | None, explicit: bool, head_exists: bool
) -> str:
    if base_ref is not None:
        merge_base = run_git(root, "merge-base", "--", base_ref, "HEAD")
        if merge_base.returncode == 0:
            return merge_base.stdout.decode("ascii").strip()
        if explicit:
            raise ChangedFilesError(
                f"no merge base between '{base_ref}' and HEAD (shallow clone?)."
            )
    return "HEAD" if head_exists else "--cached"


def list_changed_files(*, root: Path, base_ref: str | None = None) -> list[Path]:
    """Changed files under `root` as absolute paths, sorted.

    Committed changes since the merge base with the base ref, uncommitted
    changes, and untracked files. Without an explicit base, the base is the
    first of `DEFAULT_BASE_REFS` that exists. If it has no merge base,
    compare against HEAD (or include staged files before the first commit).
    An explicit base must resolve.
    """
    resolved, head_exists = resolve_base_ref(root=root, explicit=base_ref)
    base = resolve_diff_base(
        root=root,
        base_ref=resolved,
        explicit=base_ref is not None,
        head_exists=head_exists,
    )
    names = read_git_paths(
        root, "diff", "--relative", "--name-only", "--diff-filter=ACMRT", base, "--"
    )
    names += read_git_paths(root, "ls-files", "--others", "--exclude-standard")
    return sorted(
        path
        for name in names
        if not (path := root / name).is_symlink() and path.is_file()
    )
