import contextlib
import os
import shutil
import stat
from pathlib import Path
from uuid import uuid4

from .environment import read_environment


def locate_cache_root() -> Path:
    cache_home = Path(read_environment().get("XDG_CACHE_HOME", ""))
    if cache_home.is_absolute():
        return cache_home / "rulepack"
    return Path.home() / ".cache" / "rulepack"


def write_text_atomically(*, path: Path, text: str) -> None:
    # Writes through a symlink. Path.resolve raises on a loop on Python 3.12.
    target = Path(os.path.realpath(path))
    mode = None
    if target.is_file():
        if target.read_bytes() == text.encode("utf-8"):
            return
        mode = target.stat().st_mode
    temporary = target.with_name(f".{uuid4().hex}.tmp")
    # A rewrite stays private until it takes the target's mode.
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o666 if mode is None else 0o600,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as pending:
            pending.write(text)
        if mode is not None:
            shutil.copymode(target, temporary)
            # Only Windows needs this; POSIX refuses it for another user's file.
            with contextlib.suppress(OSError):
                target.chmod(mode | stat.S_IWRITE)
        temporary.replace(target)
    except BaseException:
        if mode is not None:
            with contextlib.suppress(OSError):
                target.chmod(mode)
        raise
    finally:
        if temporary.exists():
            # A copied read-only mode can prevent cleanup on Windows.
            temporary.chmod(stat.S_IREAD | stat.S_IWRITE)
            temporary.unlink()


def prune_oldest_files(*, directory: Path, pattern: str, keep: int) -> None:
    candidates = list(directory.glob(pattern))
    if len(candidates) <= keep:
        return
    modification_times: dict[Path, float] = {}
    for candidate in candidates:
        # A parallel run can delete a file at any moment.
        with contextlib.suppress(OSError):
            modification_times[candidate] = candidate.stat().st_mtime
    newest_first = sorted(
        modification_times, key=modification_times.__getitem__, reverse=True
    )
    for stale in newest_first[keep:]:
        with contextlib.suppress(OSError):
            stale.unlink()


def move_into_place(pending: Path, final: Path) -> None:
    """Publish `pending` unless a parallel run got there first.

    pre-commit runs hooks in parallel, so two runs can fetch the same thing at once.
    """
    try:
        pending.replace(final)
    except OSError:
        if not final.is_dir():
            raise
