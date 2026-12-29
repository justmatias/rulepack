import re
from pathlib import Path, PurePath
from typing import Self, assert_never

from pydantic import Field
from wcmatch import glob

from rulepack.core.errors import LintError
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import (
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    FullScan,
    ScanSelection,
)
from rulepack.core.ports import ProjectStore, WorkspaceVcs
from rulepack.core.shared import StrictModel

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


class ExclusionPattern(StrictModel):
    """One `scan.exclude` entry translated into a wcmatch pattern."""

    pattern: str = Field(
        description="wcmatch glob pattern relative to the config root."
    )
    directories_only: bool = Field(
        description="Whether only ancestor directories of a file can match."
    )

    def hides(self, relative: PurePath) -> bool:
        """Whether this pattern hides `relative`, a path from the config root."""
        # A full scan skips a matching directory with everything in it, so each
        # parent of the file is tried too. The last parent is `.`, the root.
        candidates = list(relative.parents[:-1])
        if not self.directories_only:
            candidates.append(relative)
        return any(
            glob.globmatch(candidate.as_posix(), self.pattern, flags=GLOB_FLAGS)
            for candidate in candidates
        )

    @classmethod
    def parse(cls, exclusion: str) -> Self | None:
        """Translate one gitignore-style exclusion to a wcmatch pattern.

        Returns None when ast-grep can never match the pattern.
        """
        # Trailing spaces do not count, unless escaped by an odd run of backslashes.
        exclusion = re.sub(r"((?:^|[^\\])(?:\\\\)*) +\Z", r"\1", exclusion)

        # A trailing slash means directories only.
        directories_only = exclusion.endswith("/")
        pattern = exclusion.removesuffix("/")

        # `**//` hides every directory.
        if re.fullmatch(r"/?(\*\*/)+", pattern):
            pattern = "**"

        # Without a slash, a pattern matches at any depth; with one, from the root.
        if "/" not in pattern:
            pattern = f"**/{pattern}"
        pattern = pattern.removeprefix("/")

        # ast-grep matches any other `//` literally, so no path matches it, while
        # wcmatch would read it as one slash.
        if "//" in pattern:
            return None

        return cls(pattern=pattern, directories_only=directories_only)


def is_excluded(*, path: Path, root: Path, exclusions: list[ExclusionPattern]) -> bool:
    if not path.is_relative_to(root):
        return False
    relative = path.relative_to(root)
    return any(exclusion.hides(relative) for exclusion in exclusions)


def select_files(
    *, config: ResolvedConfig, paths: list[Path], projects: ProjectStore
) -> list[Path]:
    """The given files that exist and are not excluded."""
    root = config.root.resolve()
    exclusions = [
        parsed
        for raw in config.values.scan.exclude
        if (parsed := ExclusionPattern.parse(raw)) is not None
    ]
    return sorted(
        path
        for path in projects.filter_existing_files(paths)
        if not is_excluded(path=path, root=root, exclusions=exclusions)
    )


# pylint: disable-next=too-many-arguments  # the ports are bundled in a later PR
def select_scan(
    *,
    config: ResolvedConfig,
    vcs: WorkspaceVcs,
    projects: ProjectStore,
    files: list[Path] | None = None,
    changed: bool = False,
    base_ref: str | None = None,
    uncommitted: bool = False,
) -> ScanSelection:
    """The files to scan: `files`, the changed files, or every file.

    `base_ref` and `uncommitted` apply only to changed files; `uncommitted`
    leaves out committed changes.
    """
    if files is not None:
        selected = select_files(config=config, paths=files, projects=projects)
        return ExplicitFiles(files=selected) if selected else EmptySelection()
    if not changed:
        return FullScan()
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    changes = vcs.list_changed_files(
        root=config.root, base_ref=base_ref, uncommitted=uncommitted
    )
    match changes:
        case EmptySelection():
            return changes
        case ChangedSelection(files=paths, diff_base=diff_base):
            if not (
                selected := select_files(config=config, paths=paths, projects=projects)
            ):
                return EmptySelection()
            return ChangedSelection(files=selected, diff_base=diff_base)
        case _ as unreachable:
            assert_never(unreachable)
