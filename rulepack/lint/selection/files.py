import re
from pathlib import Path, PurePath

from pydantic import Field

from rulepack.config import ResolvedConfig
from rulepack.lint.models import LintError
from rulepack.utils import StrictModel

from .git import list_changed_files
from .models import ScanSelection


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
        # Only exclusions need wcmatch, so scans without any skip this import.
        from wcmatch import glob  # pylint: disable=import-outside-toplevel

        flags = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE
        # A full scan skips a matching directory with everything in it, so each
        # parent of the file is tried too. The last parent is `.`, the root.
        candidates = list(relative.parents[:-1])
        if not self.directories_only:
            candidates.append(relative)
        return any(
            glob.globmatch(candidate.as_posix(), self.pattern, flags=flags)
            for candidate in candidates
        )


def parse_exclusion(exclusion: str) -> ExclusionPattern | None:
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

    return ExclusionPattern(pattern=pattern, directories_only=directories_only)


def is_excluded(*, path: Path, root: Path, exclusions: list[ExclusionPattern]) -> bool:
    if not path.is_relative_to(root):
        return False
    relative = path.relative_to(root)
    return any(exclusion.hides(relative) for exclusion in exclusions)


def select_files(config: ResolvedConfig, paths: list[Path]) -> list[Path]:
    """The given files that exist and are not excluded."""
    root = config.root.resolve()
    exclusions = [
        parsed
        for raw in config.values.scan.exclude
        if (parsed := parse_exclusion(raw)) is not None
    ]
    files = {path.resolve() for path in paths}
    return sorted(
        path
        for path in files
        if path.is_file()
        and not is_excluded(path=path, root=root, exclusions=exclusions)
    )


def select_scan(
    *,
    config: ResolvedConfig,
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
        return ScanSelection(files=select_files(config, files))
    if not changed:
        return ScanSelection()
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    changes = list_changed_files(
        root=config.root, base_ref=base_ref, uncommitted=uncommitted
    )
    return ScanSelection(
        files=select_files(config, changes.paths), diff_base=changes.diff_base
    )
