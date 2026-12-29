from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.config import GitSource
from rulepack.core.models.lint import ChangedLines, ChangedSelection, EmptySelection
from rulepack.core.models.packs import LockEntry, SourceRefs
from rulepack.core.ports import SourceVcs, WorkspaceVcs
from rulepack.core.shared import CommitHash


@dataclass(frozen=True, slots=True)
class FakeWorkspaceVcs(WorkspaceVcs):
    """A project whose changed files and lines are given."""

    changes: EmptySelection | ChangedSelection
    changed_lines: ChangedLines

    def list_changed_files(
        self, *, root: Path, base_ref: str | None = None, uncommitted: bool = False
    ) -> EmptySelection | ChangedSelection:
        return self.changes

    def read_changed_lines(
        self, *, root: Path, files: set[str], base: str = "HEAD"
    ) -> ChangedLines:
        return self.changed_lines


@dataclass(frozen=True, slots=True)
class FakeSourceVcs(SourceVcs):
    """Git sources that all have the same refs and files."""

    refs: SourceRefs
    commits: dict[str, CommitHash]
    root: Path
    fetched: list[CommitHash] = field(default_factory=list)

    def read_refs(self, url: str) -> SourceRefs:
        return self.refs

    def pin(self, source: GitSource) -> LockEntry:
        return LockEntry(
            git=source.git, ref=source.ref, commit=self.commits[source.ref]
        )

    def fetch_commit(self, url: str, commit: CommitHash) -> Path:
        self.fetched.append(commit)
        return self.root
