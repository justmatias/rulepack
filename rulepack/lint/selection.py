from pathlib import Path

from wcmatch import glob

from rulepack.config import ResolvedConfig

from .changed_files import list_changed_files, read_staged_blobs
from .models import LintError, ScanSelection

GLOB_FLAGS = glob.GLOBSTAR | glob.DOTMATCH | glob.BRACE | glob.FORCEUNIX | glob.CASE


def matches_scan_config(path: Path, config: ResolvedConfig) -> bool:
    extensions = config.values.scan.extensions
    if extensions is not None and path.suffix not in extensions:
        return False
    root = config.root.resolve()
    if any(
        path.is_relative_to(fixture.resolve())
        for fixture in config.values.fixtures.invalid
    ):
        return False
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
    """The given files that exist, have a scanned extension and are not excluded."""
    files = {path.resolve() for path in paths}
    return sorted(
        path for path in files if path.is_file() and matches_scan_config(path, config)
    )


def select_scan(
    *,
    config: ResolvedConfig,
    files: list[Path] | None = None,
    changed: bool = False,
    staged: bool = False,
    base_ref: str | None = None,
) -> ScanSelection:
    """The files to scan: `files`, the staged or changed files, or every file.

    `staged` reads files from the index, so a staged file is selected even
    when its working copy is missing. `base_ref` applies only to changed files.
    """
    if files is not None:
        return ScanSelection(files=select_files(config, files))
    if not changed and not staged:
        return ScanSelection()
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    if staged:
        staged_blobs = {
            path: object_id
            for path, object_id in read_staged_blobs(config.root).items()
            if matches_scan_config(path, config)
        }
        return ScanSelection(files=sorted(staged_blobs), staged_blobs=staged_blobs)
    changed_files = list_changed_files(
        root=config.root,
        base_ref=base_ref,
        default_base_ref=config.values.changed.base_ref,
    )
    return ScanSelection(files=select_files(config, changed_files))
