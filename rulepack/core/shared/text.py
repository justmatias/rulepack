import re


def redact_credentials(text: str) -> str:
    """Remove the userinfo from every `scheme://userinfo@host` URL in `text`."""
    # Up to the last `@` before the path: a password can hold `@` itself.
    return re.sub(r"(?<=://)[^/\s]*@", "", text)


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
