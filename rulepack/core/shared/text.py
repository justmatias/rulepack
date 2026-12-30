import re


def redact_credentials(text: str) -> str:
    # Up to the last `@` before the path: a password can hold `@` itself.
    return re.sub(r"(?<=://)[^/\s]*@", "", text)


def collapse_text(text: str) -> str:
    printable = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(printable.split())


def truncate_text(text: str, *, limit: int) -> str:
    if len(text) <= limit:
        return text
    if limit <= 3:
        return "." * limit
    return text[: limit - 3].rstrip() + "..."
