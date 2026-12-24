from pathlib import Path

from wcmatch import glob

from rulepack.config import ResolvedConfig
from rulepack.lint.models import LintError

from .git import list_changed_files
from .models import ScanSelection

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


def matches_scan_config(path: Path, config: ResolvedConfig) -> bool:
    root = config.root.resolve()
    if not path.is_relative_to(root):
        return True
    relative = path.relative_to(root)
    for exclusion in config.values.scan.exclude:
        pattern = (
            exclusion.removeprefix("/")
            if "/" in exclusion.rstrip("/")
            else f"**/{exclusion}"
        )
        if glob.globmatch(relative.as_posix(), pattern, flags=GLOB_FLAGS):
            return False
        # A full scan prunes matching directories before visiting their files.
        if any(
            glob.globmatch(f"{parent.as_posix()}/", pattern, flags=GLOB_FLAGS)
            for parent in relative.parents[:-1]
        ):
            return False
    return True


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
