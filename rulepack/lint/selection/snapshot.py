from pathlib import Path

from rulepack.config import ResolvedConfig

from .git import read_blobs
from .models import ScanSelection


def write_staged_snapshot(
    *, config: ResolvedConfig, selection: ScanSelection, directory: Path
) -> Path:
    """Write the staged blobs under `directory` and return the project root there."""
    git_root = config.git_root
    assert git_root is not None
    contents = read_blobs(git_root, list(selection.staged_blobs.values()))
    for path, content in zip(selection.staged_blobs, contents, strict=True):
        target = directory / path.relative_to(git_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    scan_root = directory / config.root.relative_to(git_root)
    scan_root.mkdir(parents=True, exist_ok=True)
    return scan_root
