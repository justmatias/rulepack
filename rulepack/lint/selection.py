import fnmatch
from pathlib import Path

from rulepack.config import ResolvedConfig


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
    relative = path.relative_to(root).as_posix()
    return not any(
        fnmatch.fnmatch(relative, pattern) for pattern in config.values.scan.exclude
    )


def select_files(config: ResolvedConfig, paths: list[Path]) -> list[Path]:
    """The given files that exist, have a scanned extension and are not excluded."""
    files = {path.resolve() for path in paths}
    return sorted(
        path for path in files if path.is_file() and matches_scan_config(path, config)
    )
