from pathlib import Path

import tomlkit

from rulepack.adapters.runtime import write_text_atomically
from rulepack.config import read_toml_model
from rulepack.core.models.packs import Lock

LOCK_HEADER = "# Written by `rulepack packs lock`. Commit this file.\n\n"


def read_lock(path: Path) -> Lock:
    """The lock at `path`, or an empty one when the file is missing."""
    if not path.is_file():
        return Lock()
    return read_toml_model(path, Lock)


def render_lock(lock: Lock) -> str:
    ordered = Lock(sources=dict(sorted(lock.sources.items())))
    return LOCK_HEADER + tomlkit.dumps(ordered.model_dump())


def write_lock(path: Path, lock: Lock) -> None:
    """Write through a temporary file and a rename; an unchanged lock is not touched."""
    write_text_atomically(path=path, text=render_lock(lock))
