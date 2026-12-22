import os
import shutil
import stat
from pathlib import Path
from typing import TextIO
from uuid import uuid4


def collapse_text(text: str) -> str:
    """Replace non-printable characters and runs of whitespace with single spaces."""
    printable = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(printable.split())


def locate_cache_root() -> Path:
    """The user's own rulepack folder for pack sources and hook state."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "rulepack"


def write_to_stream(stream: TextIO, output: str) -> None:
    """Write `output`, escaping characters the stream's encoding cannot hold."""
    encoding = stream.encoding or "utf-8"
    stream.write(output.encode(encoding, errors="backslashreplace").decode(encoding))


def write_text_atomically(*, path: Path, text: str, creation_mode: int = 0o600) -> None:
    """Write through a temporary file and a rename; unchanged text is not rewritten."""
    existing_file = path.is_file()
    if existing_file and path.read_bytes() == text.encode("utf-8"):
        return
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    staging_mode = 0o600 if existing_file else creation_mode
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, staging_mode)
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
