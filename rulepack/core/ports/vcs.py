from abc import abstractmethod
from pathlib import Path
from typing import Protocol

from rulepack.core.models.config import GitSource
from rulepack.core.models.lint import ChangedLines, ChangedSelection, EmptySelection
from rulepack.core.models.packs import LockEntry, SourceRefs
from rulepack.core.shared import CommitHash

# origin/HEAD names the remote's default branch when the clone recorded it.
DEFAULT_BASE_REFS = ("origin/HEAD", "origin/main", "main", "origin/master", "master")


class WorkspaceVcs(Protocol):
    @abstractmethod
    def list_changed_files(
        self, *, root: Path, base_ref: str | None = None
    ) -> EmptySelection | ChangedSelection:
        """Changed files under `root`, and the commit they were compared with.

        Committed changes since the merge base with `base_ref`, uncommitted
        changes, and untracked files. Without `base_ref`, the base is the first
        of `DEFAULT_BASE_REFS` that exists. Before the first commit there is
        nothing to compare with, and staged and untracked files are listed.

        Raises `LintError` when version control fails or runs out of time, and
        when the base does not exist or has no merge base with HEAD.
        """
        ...

    @abstractmethod
    def read_changed_lines(
        self, *, root: Path, files: set[str], base: str = "HEAD"
    ) -> ChangedLines:
        """The changed line ranges of `files` since `base`, and untracked files.

        Raises `LintError` when version control fails or runs out of time,
        including outside a repository and before the first commit.
        """
        ...


class SourceVcs(Protocol):
    @abstractmethod
    def read_refs(self, url: str) -> SourceRefs:
        """The source's branches and tags, up to date."""
        ...

    @abstractmethod
    def pin(self, source: GitSource) -> LockEntry:
        """The lock entry for the commit `source.ref` names now."""
        ...

    @abstractmethod
    def fetch_commit(self, url: str, commit: CommitHash) -> Path: ...
