import os
from pathlib import Path

from rulepack.core.errors import ConfigError


def resolve_inside(*, root: Path, relative: Path, field_label: str) -> Path:
    """`root / relative`, which must not leave `root`."""
    # Path.resolve raises RuntimeError for a symlink loop on Python 3.12.
    path = Path(os.path.realpath(root / relative))
    if not path.is_relative_to(os.path.realpath(root)):
        raise ConfigError(f"{root}: {field_label} escapes the source")
    return path
