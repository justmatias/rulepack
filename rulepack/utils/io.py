import os
import shutil
import stat
from pathlib import Path
from uuid import uuid4


def write_text_atomically(path: Path, text: str, *, creation_mode: int = 0o600) -> None:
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
