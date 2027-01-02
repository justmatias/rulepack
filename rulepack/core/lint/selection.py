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
)
from rulepack.core.ports import ProjectStore, WorkspaceVcs
from rulepack.core.shared import StrictModel

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


class ExclusionPattern(StrictModel):
    pattern: str = Field(
        description="wcmatch glob pattern relative to the config root."
    )
    directories_only: bool

    def hides(self, relative: PurePath) -> bool:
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


def list_scannable_files(
    *, config: ResolvedConfig, paths: list[Path], projects: ProjectStore
) -> list[Path]:
    exclusions = [
        parsed
        for raw in config.values.scan.exclude
        if (parsed := ExclusionPattern.parse(raw)) is not None
    ]
    return sorted(
        path
        for path in projects.filter_existing_files(paths)
        if not is_excluded(path=path, root=config.root, exclusions=exclusions)
    )


def select_files(
    *, config: ResolvedConfig, paths: list[Path], projects: ProjectStore
) -> EmptySelection | ExplicitFiles:
    files = list_scannable_files(config=config, paths=paths, projects=projects)
    return ExplicitFiles(files=files) if files else EmptySelection()


def select_changed_files(
    *,
    config: ResolvedConfig,
    base_ref: str | None,
    vcs: WorkspaceVcs,
    projects: ProjectStore,
) -> EmptySelection | ChangedSelection:
    """Without `base_ref`, compare with the default branch."""
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    changes = vcs.list_changed_files(root=config.root, base_ref=base_ref)
    match changes:
        case EmptySelection():
            return changes
        case ChangedSelection(files=paths, diff_base=diff_base):
            files = list_scannable_files(config=config, paths=paths, projects=projects)
            if not files:
                return EmptySelection()
            return ChangedSelection(files=files, diff_base=diff_base)
        case _ as unreachable:
            assert_never(unreachable)
