import hashlib
import io
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Literal, cast

from rulepack.adapters.runtime import (
    copy_environment_without,
    load_settings,
    locate_cache_root,
    move_into_place,
)
from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource
from rulepack.core.models.packs import LockEntry, SourceRefs
from rulepack.core.ports import SourceVcs
from rulepack.core.shared import CommitHash, limit_timeout, redact_credentials

from .process import run_git_process

# Git hooks export these, and they override `cwd`: a source command would run on the
# user's repository. This is `git rev-parse --local-env-vars` without
# GIT_CONFIG_COUNT and GIT_CONFIG_PARAMETERS, which can hold a source's credentials.
REPOSITORY_VARIABLES = frozenset({
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_CONFIG",
    "GIT_DIR",
    "GIT_GRAFT_FILE",
    "GIT_IMPLICIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_NO_REPLACE_OBJECTS",
    "GIT_OBJECT_DIRECTORY",
    "GIT_PREFIX",
    "GIT_REPLACE_REF_BASE",
    "GIT_SHALLOW_FILE",
    "GIT_WORK_TREE",
})


class GitSourceAdapter(SourceVcs):
    """Git sources, read from bare clones that each instance refreshes once."""

    def __init__(self) -> None:
        self._clones: dict[str, Path] = {}
        self._refs: dict[str, SourceRefs] = {}

    def read_refs(self, url: str) -> SourceRefs:
        if url not in self._refs:
            clone = self._refresh_clone(url)
            self._refs[url] = SourceRefs(
                tags=self._list_ref_names(clone, "refs/tags"),
                branches=self._list_ref_names(clone, "refs/heads"),
            )
        return self._refs[url]

    def pin(self, source: GitSource) -> LockEntry:
        commit = GitSourceAdapter.read_commit_id(
            self._refresh_clone(source.git), source.ref
        )
        return LockEntry(git=source.git, ref=source.ref, commit=commit)

    def fetch_commit(self, url: str, commit: CommitHash) -> Path:
        """The commit's files in the cache, extracted through a temporary folder."""
        final = GitSourceAdapter.locate_cache_directory(url) / commit
        if final.is_dir():
            return final
        clone = final.parent / "clone.git"
        try:
            resolved = GitSourceAdapter.read_commit_id(clone, commit)
        except (ConfigError, OSError):
            clone = self._refresh_clone(url)
            resolved = GitSourceAdapter.read_commit_id(clone, commit)
        if resolved != commit:
            raise ConfigError(f"locked object {commit} does not name its own commit")
        settings = load_settings()
        archive = GitSourceAdapter.run_git(
            "archive",
            "--format=tar",
            commit,
            cwd=clone,
            timeout=settings.RULEPACK_GIT_TIMEOUT,
            source=url,
        )
        with tempfile.TemporaryDirectory(dir=final.parent, prefix="commit-") as name:
            pending = Path(name)
            try:
                with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                    tar.extractall(pending, filter="data")
            except tarfile.TarError as error:
                raise ConfigError(
                    f"cannot extract commit {commit} of {redact_credentials(url)}: {error}"
                ) from error
            move_into_place(pending, final)
        return final

    def _refresh_clone(self, url: str) -> Path:
        if url not in self._clones:
            self._clones[url] = GitSourceAdapter.fetch_clone(url)
        return self._clones[url]

    @staticmethod
    def locate_cache_directory(url: str) -> Path:
        # 16 hex digits keep clone paths under Windows' 260-character limit.
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        return locate_cache_root() / "sources" / key

    @staticmethod
    def run_git(
        *arguments: str,
        cwd: Path | None = None,
        timeout: float | None = None,
        source: str | None = None,
    ) -> bytes:
        effective_timeout = limit_timeout(timeout)
        target = f" for {source}" if source is not None else ""
        try:
            completed = run_git_process(
                *arguments,
                cwd=cwd,
                timeout=effective_timeout,
                env=copy_environment_without(REPOSITORY_VARIABLES),
            )
        except subprocess.TimeoutExpired as error:
            message = (
                f"git {' '.join(arguments)} failed{target}: "
                f"timed out after {cast(float, effective_timeout):g}s"
            )
            raise ConfigError(redact_credentials(message)) from error
        except OSError as error:
            message = f"failed to run git {' '.join(arguments)}{target}: {error}"
            raise ConfigError(redact_credentials(message)) from error
        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            message = f"git {' '.join(arguments)} failed{target}: {stderr}"
            raise ConfigError(redact_credentials(message))
        return completed.stdout

    @staticmethod
    def fetch_clone(url: str) -> Path:
        """A blob-less bare clone of the source with every branch and tag, up to date."""
        settings = load_settings()
        clone = GitSourceAdapter.locate_cache_directory(url) / "clone.git"
        if not clone.is_dir():
            clone.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=clone.parent, prefix="clone-") as name:
                pending = Path(name)
                GitSourceAdapter.run_git(
                    "clone",
                    "--quiet",
                    "--bare",
                    "--filter=blob:none",
                    "--",
                    url,
                    str(pending),
                    timeout=settings.RULEPACK_GIT_TIMEOUT,
                    source=url,
                )
                move_into_place(pending, clone)
            return clone
        GitSourceAdapter.run_git(
            "fetch", "--quiet", "--prune", "--filter=blob:none", "origin",
            "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
            cwd=clone,
            timeout=settings.RULEPACK_GIT_TIMEOUT,
            source=url,
        )  # fmt: skip
        return clone

    @staticmethod
    def read_commit_id(clone: Path, ref: str) -> str:
        return (
            GitSourceAdapter
            .run_git(
                "rev-parse",
                "--verify",
                "--end-of-options",
                f"{ref}^{{commit}}",
                cwd=clone,
            )
            .decode()
            .strip()
        )

    @staticmethod
    def _list_ref_names(
        clone: Path, namespace: Literal["refs/heads", "refs/tags"]
    ) -> set[str]:
        """The short names of the refs in `namespace`."""
        listing = GitSourceAdapter.run_git(
            "for-each-ref", "--format=%(refname)", namespace, cwd=clone
        )
        return {
            line.removeprefix(f"{namespace}/") for line in listing.decode().splitlines()
        }
