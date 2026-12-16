import os
import subprocess
from pathlib import Path

from rulepack.errors import OperationalError


class ChangedFilesError(OperationalError):
    pass


def run_git(
    root: Path, *arguments: str, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=root,
            input=stdin,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise ChangedFilesError(
            f"failed to run git {' '.join(arguments)}: {error}"
        ) from error


def read_git_output(root: Path, *arguments: str, stdin: bytes | None = None) -> bytes:
    completed = run_git(root, *arguments, stdin=stdin)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ChangedFilesError(f"git {' '.join(arguments)} failed: {message}")
    return completed.stdout


def read_git_paths(root: Path, command: str, *arguments: str) -> list[str]:
    output = read_git_output(root, command, "-z", *arguments)
    return [os.fsdecode(name) for name in output.split(b"\0") if name]


def read_staged_blobs(root: Path) -> dict[Path, str]:
    output = read_git_output(
        root,
        "diff",
        "--cached",
        "--relative",
        "--raw",
        "-z",
        "--no-abbrev",
        "--no-renames",
        "--diff-filter=AMT",
    )
    fields = iter(output.split(b"\0")[:-1])
    blobs = {}
    for metadata, name in zip(fields, fields, strict=True):
        _, mode, _, object_id, _ = metadata.split()
        if mode in {b"100644", b"100755"}:
            blobs[root / os.fsdecode(name)] = object_id.decode("ascii")
    return blobs


def read_blobs(root: Path, object_ids: list[str]) -> list[bytes]:
    """The contents of each blob, in order, from one `git cat-file --batch`."""
    request = "".join(f"{object_id}\n" for object_id in object_ids).encode("ascii")
    output = read_git_output(root, "cat-file", "--batch", stdin=request)
    contents, offset = [], 0
    for _ in object_ids:
        header_end = output.index(b"\n", offset)
        start = header_end + 1
        end = start + int(output[offset:header_end].rsplit(b" ", 1)[1])
        contents.append(output[start:end])
        offset = end + 1
    return contents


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


def strip_remote_prefix(ref: str) -> str:
    """`origin/main` -> `main`; a ref without a remote prefix stays as it is."""
    return ref.split("/", 1)[1] if "/" in ref else ref


def resolve_base_ref(*, root: Path, explicit: str | None, default: str) -> str | None:
    if explicit is not None:
        if not ref_exists(root, explicit):
            raise ChangedFilesError(
                f"base ref '{explicit}' does not exist. Fetch it first "
                "(CI: actions/checkout with fetch-depth: 0)."
            )
        return explicit
    for candidate in (default, strip_remote_prefix(default)):
        if ref_exists(root, candidate):
            return candidate
    return None


def resolve_diff_base(*, root: Path, base_ref: str | None, explicit: bool) -> str:
    if base_ref is not None:
        merge_base = run_git(root, "merge-base", "--", base_ref, "HEAD")
        if merge_base.returncode == 0:
            return merge_base.stdout.decode("ascii").strip()
        if explicit:
            raise ChangedFilesError(
                f"no merge base between '{base_ref}' and HEAD (shallow clone?)."
            )
    return "HEAD" if ref_exists(root, "HEAD") else "--cached"


def list_changed_files(
    *,
    root: Path,
    base_ref: str | None = None,
    default_base_ref: str = "origin/main",
    staged: bool = False,
    extensions: list[str] | None = None,
) -> list[Path]:
    """Changed files under `root` as absolute paths, sorted.

    The Python API at `rulepack.lint.list_changed_files` supports `staged` and
    `extensions`. Use suffixes with the leading dot (for example, `[".py"]`).

    Without `staged`: committed changes since the merge base with the base ref,
    uncommitted changes, and untracked files. If the default base has no merge
    base, compare against HEAD (or include staged files before the first commit).
    An explicit base must resolve in this mode. With `staged`, select regular
    files with staged changes.
    The returned paths still point into the working tree, so opening one can
    read different contents from the index when a file is partially staged.
    """
    if staged:
        paths = set(read_staged_blobs(root))
    else:
        resolved = resolve_base_ref(
            root=root, explicit=base_ref, default=default_base_ref
        )
        base = resolve_diff_base(
            root=root, base_ref=resolved, explicit=base_ref is not None
        )
        names = read_git_paths(
            root, "diff", "--relative", "--name-only", "--diff-filter=ACMRT", base, "--"
        )
        names += read_git_paths(root, "ls-files", "--others", "--exclude-standard")
        paths = {
            path
            for name in names
            if not (path := root / name).is_symlink() and path.is_file()
        }
    return sorted(
        path for path in paths if extensions is None or path.suffix in extensions
    )
