import tempfile
from pathlib import Path


def write_text_atomically(path: Path, text: str) -> None:
    """Write through a temporary file and a rename; unchanged text is not rewritten."""
    if path.is_file() and path.read_bytes() == text.encode("utf-8"):
        return
    # newline="\n": the same bytes on every OS, so a file written on Windows
    # does not churn against one written elsewhere.
    with tempfile.NamedTemporaryFile(
        "w",
        dir=path.parent,
        delete_on_close=False,
        encoding="utf-8",
        newline="\n",
        suffix=".tmp",
    ) as pending:
        pending.write(text)
        pending.close()
        Path(pending.name).replace(path)
