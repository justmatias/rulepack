from abc import abstractmethod
from pathlib import Path
from typing import Protocol

from rulepack.core.models.config import GitSource
from rulepack.core.models.lint import ChangedLines, ChangedSelection, EmptySelection
from rulepack.core.models.packs import LockEntry, SourceRefs
from rulepack.core.shared import CommitHash

# origin/HEAD names the remote's default branch when the clone recorded it.
DEFAULT_BASE_REFS = ("origin/HEAD", "origin/main", "main")


class WorkspaceVcs(Protocol):
    """Version control of the project being linted."""

    @abstractmethod
    def list_changed_files(
        self, *, root: Path, base_ref: str | None = None, uncommitted: bool = False
    ) -> EmptySelection | ChangedSelection:
        """Changed files under `root`, and the commit they were compared with.

        Committed changes since the merge base with the base ref, uncommitted
        changes, and untracked files. Without an explicit base, the base is the
        first of `DEFAULT_BASE_REFS` that exists. If it has no merge base,
        compare against HEAD (or include staged files before the first commit).
        An explicit base must resolve. With `uncommitted`, no base ref is
        compared: only uncommitted changes and untracked files are listed.

        Raises `LintError` when version control fails, including an explicit
        base that does not resolve, and `DeadlineExceededError` when it times
        out.
        """
        ...

    @abstractmethod
    def read_changed_lines(
        self, *, root: Path, files: set[str], base: str = "HEAD"
    ) -> ChangedLines:
        """The changed line ranges of `files` since `base`, and untracked files.

        Raises `LintError` when version control fails, including outside a
        repository and before the first commit, and `DeadlineExceededError`
        when it times out.
        """
        ...


class SourceVcs(Protocol):
    """Version control of the git pack sources."""

    @abstractmethod
    def read_refs(self, url: str) -> SourceRefs:
        """The source's branches and tags, up to date."""
        ...

    @abstractmethod
    def pin(self, source: GitSource) -> LockEntry:
        """The lock entry for the commit `source.ref` names now."""
        ...

    @abstractmethod
    def fetch_commit(self, url: str, commit: CommitHash) -> Path:
        """A folder holding the commit's files."""
        ...
