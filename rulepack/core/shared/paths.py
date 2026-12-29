from pathlib import Path


def format_relative_posix(
    *, path: Path, root: Path, native_outside: bool = False
) -> str:
    """Format `path` relative to `root` in POSIX form, or as POSIX/native if outside."""
    if path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    return str(path) if native_outside else path.as_posix()


def normalize_file_key(path: str | Path, *, root: Path) -> str:
    """Normalize a file path to POSIX form relative to `root` when possible.

    Purely lexical: an absolute `path` and `root` must already be resolved.
    """
    candidate = Path(path)
    if candidate.is_absolute():
        return format_relative_posix(path=candidate, root=root)
    return candidate.as_posix().replace("\\", "/")
