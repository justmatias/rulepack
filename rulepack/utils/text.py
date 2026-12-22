def collapse_text(text: str) -> str:
    """Replace non-printable characters and runs of whitespace with single spaces."""
    printable = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(printable.split())


def truncate_text(text: str, *, limit: int) -> str:
    """Cap text at `limit` characters, ending with an ellipsis when truncated."""
    if len(text) <= limit:
        return text
    if limit <= 3:
        return "." * limit
    return text[: limit - 3].rstrip() + "..."
