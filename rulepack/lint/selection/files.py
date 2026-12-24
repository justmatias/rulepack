import re
from pathlib import Path

from wcmatch import glob

from rulepack.config import ResolvedConfig
from rulepack.lint.models import LintError

from .git import list_changed_files
from .models import ScanSelection

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


def is_hidden_by_exclusion(relative: Path, exclusion: str) -> bool:
    """Whether a full scan hides `relative`, a path from the config root.

    A full scan hands each exclusion to ast-grep, which reads it as a gitignore
    line. These steps apply the same reading before matching with wcmatch.
    """
    # Trailing spaces do not count, unless the last one is escaped: `name\ `.
    if not exclusion.endswith("\\ "):
        exclusion = exclusion.rstrip(" ")

    # A leading slash starts at the root; a trailing one means directories only.
    starts_at_root = exclusion.startswith("/")
    directories_only = exclusion.endswith("/")
    pattern = exclusion.removeprefix("/").removesuffix("/")

    # `**//` hides every directory.
    if re.fullmatch(r"(\*\*/)+", pattern):
        pattern = "**"

    # ast-grep matches any other `//` literally, so no path matches it, while
    # wcmatch would read it as one slash.
    if "//" in pattern:
        return False

    # Without a slash, a pattern matches a name at any depth.
    matches_at_any_depth = not starts_at_root and "/" not in pattern
    if matches_at_any_depth and pattern != "**":
        pattern = f"**/{pattern}"

    # `dir/**` hides what is inside `dir`, not `dir` itself.
    if pattern.endswith("/**"):
        pattern += "/*"

    # A full scan skips a matching directory with everything in it, so each
    # parent of the file is tried too. The last parent is `.`, the root.
    candidates = list(relative.parents[:-1])
    if not directories_only:
        candidates.append(relative)
    return any(
        glob.globmatch(candidate.as_posix(), pattern, flags=GLOB_FLAGS)
        for candidate in candidates
    )


def matches_scan_config(path: Path, config: ResolvedConfig) -> bool:
    root = config.root.resolve()
    if not path.is_relative_to(root):
        return True
    relative = path.relative_to(root)
    return not any(
        is_hidden_by_exclusion(relative, exclusion)
        for exclusion in config.values.scan.exclude
    )


def select_files(config: ResolvedConfig, paths: list[Path]) -> list[Path]:
    """The given files that exist and are not excluded."""
    files = {path.resolve() for path in paths}
    return sorted(
        path for path in files if path.is_file() and matches_scan_config(path, config)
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
