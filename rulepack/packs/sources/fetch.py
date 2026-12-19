import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import cast

from rulepack.config import ConfigError
from rulepack.utils import Settings, limit_timeout


def locate_cache_directory(url: str) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    # 16 hex digits keep clone paths under Windows' 260-character limit.
    return base / "rulepack" / "sources" / hashlib.sha256(url.encode()).hexdigest()[:16]


def run_git(
    *arguments: str,
    cwd: Path | None = None,
    timeout: float | None = None,
    source: str | None = None,
) -> bytes:
    timeout = limit_timeout(timeout)
    with (
        tempfile.TemporaryFile() as stdout_file,
        tempfile.TemporaryFile() as stderr_file,
    ):
        try:
            completed = subprocess.run(
                ["git", *arguments],
                cwd=cwd,
                stdout=stdout_file,
                stderr=stderr_file,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            target = f" for {source}" if source is not None else ""
            raise ConfigError(
                f"git {' '.join(arguments)} failed{target}: "
                f"timed out after {cast(float, timeout):g}s"
            ) from error
        except OSError as error:
            target = f" for {source}" if source is not None else ""
            raise ConfigError(
                f"failed to run git {' '.join(arguments)}{target}: {error}"
            ) from error
        if completed.returncode != 0:
            stderr_file.seek(0)
            message = stderr_file.read().decode("utf-8", errors="replace").strip()
            raise ConfigError(f"git {' '.join(arguments)} failed: {message}")
        stdout_file.seek(0)
        return stdout_file.read()


def move_into_place(pending: Path, final: Path) -> None:
    """Publish `pending` unless a parallel run got there first.

    pre-commit runs hooks in parallel, so two runs can fetch the same thing at once.
    """
    try:
        pending.replace(final)
    except OSError:
        if not final.is_dir():
            raise


def fetch_clone(url: str) -> Path:
    """A blob-less bare clone of the source with every branch and tag, up to date."""
    clone = locate_cache_directory(url) / "clone.git"
    if not clone.is_dir():
        clone.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=clone.parent, prefix="clone-") as name:
            pending = Path(name)
            run_git(
                "clone",
                "--quiet",
                "--bare",
                "--filter=blob:none",
                "--",
                url,
                str(pending),
                timeout=Settings.RULEPACK_GIT_TIMEOUT,
                source=url,
            )
            move_into_place(pending, clone)
        return clone
    run_git(
        "fetch", "--quiet", "--prune", "--filter=blob:none", "origin",
        "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
        cwd=clone,
        timeout=Settings.RULEPACK_GIT_TIMEOUT,
        source=url,
    )  # fmt: skip
    return clone


def read_commit_id(clone: Path, ref: str) -> str:
    return (
        run_git(
            "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}", cwd=clone
        )
        .decode()
        .strip()
    )


def list_ref_names(clone: Path, namespace: str) -> set[str]:
    """The short names of the refs in `namespace`: `refs/heads` or `refs/tags`."""
    listing = run_git("for-each-ref", "--format=%(refname)", namespace, cwd=clone)
    return {
        line.removeprefix(f"{namespace}/") for line in listing.decode().splitlines()
    }


def fetch_commit(url: str, commit: str) -> Path:
    """The commit's files in the cache, extracted through a temporary folder."""
    final = locate_cache_directory(url) / commit
    if final.is_dir():
        return final
    clone = final.parent / "clone.git"
    try:
        resolved = read_commit_id(clone, commit)
    except (ConfigError, OSError):
        clone = fetch_clone(url)
        resolved = read_commit_id(clone, commit)
    if resolved != commit:
        raise ConfigError(f"locked object {commit} does not name its own commit")
    archive = run_git(
        "archive",
        "--format=tar",
        commit,
        cwd=clone,
        timeout=Settings.RULEPACK_GIT_TIMEOUT,
        source=url,
    )
    with tempfile.TemporaryDirectory(dir=final.parent, prefix="commit-") as name:
        pending = Path(name)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(pending, filter="data")
        move_into_place(pending, final)
    return final
