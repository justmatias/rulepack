import re
from pathlib import Path

from wcmatch import glob

from rulepack.config import ResolvedConfig
from rulepack.lint.models import LintError

from .git import list_changed_files
from .models import ScanSelection

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


def is_hidden_by_exclusion(relative: Path, exclusion: str) -> bool:
    """Whether a full scan hides `relative`: ast-grep reads globs as gitignore lines."""
    if not exclusion.endswith("\\ "):
        exclusion = exclusion.rstrip(" ")
    pattern = exclusion.removeprefix("/")
    matches_directories_only = pattern.endswith("/")
    if matches_directories_only:
        pattern = pattern.removesuffix("/")
    if re.fullmatch(r"(\*\*/)+", pattern):
        pattern = "**"
    # ast-grep matches `//` literally, so no path matches it.
    if "//" in pattern:
        return False
    is_anchored = exclusion.startswith("/") or "/" in pattern
    if not is_anchored and pattern != "**":
        pattern = f"**/{pattern}"
    if pattern.endswith("/**"):
        pattern += "/*"
    # A full scan prunes matching directories before visiting their files.
    candidates = list(relative.parents[:-1])
    if not matches_directories_only:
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
