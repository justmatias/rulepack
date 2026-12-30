import contextlib
import os
import shutil
import stat
from pathlib import Path
from uuid import uuid4

from .environment import read_environment


def locate_cache_root() -> Path:
    """The user's own rulepack folder for pack sources and hook state."""
    cache_home = Path(read_environment().get("XDG_CACHE_HOME", ""))
    if cache_home.is_absolute():
        return cache_home / "rulepack"
    return Path.home() / ".cache" / "rulepack"


def write_text_atomically(*, path: Path, text: str) -> None:
    """Write through a temporary file and a rename; unchanged text is not rewritten."""
    existing_file = path.is_file()
    if existing_file and path.read_bytes() == text.encode("utf-8"):
        return
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as pending:
            pending.write(text)
        if existing_file:
            shutil.copymode(path, temporary)
        temporary.replace(path)
    finally:
        if temporary.exists():
            # A copied read-only mode can prevent cleanup on Windows.
            temporary.chmod(stat.S_IREAD | stat.S_IWRITE)
            temporary.unlink()


def prune_oldest_files(*, directory: Path, pattern: str, keep: int) -> None:
    """Delete all but the `keep` most recently modified files matching `pattern`."""
    candidates = list(directory.glob(pattern))
    if len(candidates) <= keep:
        return
    ranked = sorted(candidates, key=_read_modification_time, reverse=True)
    for stale in ranked[keep:]:
        with contextlib.suppress(OSError):
            stale.unlink()


def _read_modification_time(path: Path) -> float:
    """The file's modification time, or 0 when it cannot be read."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def move_into_place(pending: Path, final: Path) -> None:
    """Publish `pending` unless a parallel run got there first.

    pre-commit runs hooks in parallel, so two runs can fetch the same thing at once.
    """
    try:
        pending.replace(final)
    except OSError:
        if not final.is_dir():
            raise
