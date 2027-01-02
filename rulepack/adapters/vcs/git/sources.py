import contextlib
import hashlib
import io
import tarfile
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import Literal

from rulepack.adapters.runtime import (
    copy_environment_without,
    load_settings,
    locate_cache_root,
    move_into_place,
    run_process,
)
from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource
from rulepack.core.models.packs import LockEntry, SourceRefs
from rulepack.core.ports import SourceVcs
from rulepack.core.shared import CommitHash, limit_timeout, redact_credentials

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


class GitSourceVcs(SourceVcs):
    LOCK_NAME = "fetch.lock"

    def __init__(self) -> None:
        self._clones: dict[str, Path] = {}

    def read_refs(self, url: str) -> SourceRefs:
        clone = self._refresh_clone(url)
        return SourceRefs(
            tags=self._list_ref_names(clone, "refs/tags"),
            branches=self._list_ref_names(clone, "refs/heads"),
        )

    def pin(self, source: GitSource) -> LockEntry:
        commit = self._read_commit_id(
            clone=self._refresh_clone(source.git), ref=source.ref
        )
        return LockEntry(git=source.git, ref=source.ref, commit=commit)

    def fetch_commit(self, url: str, commit: CommitHash) -> Path:
        final = self._locate_cache_directory(url) / commit
        if final.is_dir():
            return final
        source_directory = final.parent
        clone = source_directory / "clone.git"
        with self._lock_cache(url=url, directory=source_directory):
            if final.is_dir():
                return final
            if not self._clone_contains(clone, commit):
                self._refresh_locked(url=url, clone=clone)
            resolved = self._read_commit_id(clone=clone, ref=commit)
            if resolved != commit:
                raise ConfigError(
                    f"locked object {commit} does not name its own commit"
                )
            settings = load_settings()
            archive = self._run_git(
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
            self._clones[url] = self._fetch_clone(url)
        return self._clones[url]

    @classmethod
    def _clone_contains(cls, clone: Path, commit: str) -> bool:
        try:
            cls._read_commit_id(clone=clone, ref=commit, local_only=True)
        except (ConfigError, OSError):
            return False
        return True

    @staticmethod
    def _locate_cache_directory(url: str) -> Path:
        # 16 hex digits keep clone paths under Windows' 260-character limit.
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        return locate_cache_root() / "sources" / key

    @staticmethod
    def _run_git(
        *arguments: str,
        cwd: Path | None = None,
        timeout: float | None = None,
        source: str | None = None,
        local_only: bool = False,
    ) -> bytes:
        target = f" for {source}" if source is not None else ""
        environment = copy_environment_without(REPOSITORY_VARIABLES)
        if local_only:
            environment["GIT_NO_LAZY_FETCH"] = "1"
        try:
            completed = run_process(
                command=["git", *arguments],
                cwd=cwd,
                timeout=timeout,
                env=environment,
            )
        except OSError as error:
            message = f"failed to run git {' '.join(arguments)}{target}: {error}"
            raise ConfigError(redact_credentials(message)) from error
        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            message = f"git {' '.join(arguments)} failed{target}: {stderr}"
            raise ConfigError(redact_credentials(message))
        return completed.stdout

    @classmethod
    @contextlib.contextmanager
    def _lock_cache(cls, *, url: str, directory: Path) -> Generator[None, None, None]:
        # Imported on first fetch so commands that never lock skip sqlite3.
        import sqlite3  # pylint: disable=import-outside-toplevel

        timeout = limit_timeout(load_settings().RULEPACK_GIT_TIMEOUT)
        directory.mkdir(parents=True, exist_ok=True)
        try:
            with contextlib.closing(
                sqlite3.connect(directory / cls.LOCK_NAME, timeout=timeout)
            ) as lock:
                lock.execute("BEGIN IMMEDIATE")
                yield
        except sqlite3.Error as error:
            message = f"timed out waiting for the fetch lock of {url}: {error}"
            raise ConfigError(redact_credentials(message)) from error

    @classmethod
    def _refresh_locked(cls, *, url: str, clone: Path) -> None:
        settings = load_settings()
        if not clone.is_dir():
            with tempfile.TemporaryDirectory(dir=clone.parent, prefix="clone-") as name:
                pending = Path(name)
                cls._run_git(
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
            return
        cls._run_git(
            "fetch", "--quiet", "--prune", "--filter=blob:none", "origin",
            "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
            cwd=clone,
            timeout=settings.RULEPACK_GIT_TIMEOUT,
            source=url,
        )  # fmt: skip

    @classmethod
    def _fetch_clone(cls, url: str) -> Path:
        source_directory = cls._locate_cache_directory(url)
        clone = source_directory / "clone.git"
        with cls._lock_cache(url=url, directory=source_directory):
            cls._refresh_locked(url=url, clone=clone)
        return clone

    @classmethod
    def _read_commit_id(cls, *, clone: Path, ref: str, local_only: bool = False) -> str:
        return (
            cls
            ._run_git(
                "rev-parse",
                "--verify",
                "--end-of-options",
                f"{ref}^{{commit}}",
                cwd=clone,
                local_only=local_only,
            )
            .decode()
            .strip()
        )

    @classmethod
    def _list_ref_names(
        cls, clone: Path, namespace: Literal["refs/heads", "refs/tags"]
    ) -> set[str]:
        listing = cls._run_git(
            "for-each-ref", "--format=%(refname)", namespace, cwd=clone
        )
        return {
            line.removeprefix(f"{namespace}/") for line in listing.decode().splitlines()
        }
