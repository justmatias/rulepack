import json
import re

BARE_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def format_toml_string(value: str) -> str:
    # TOML forbids a raw U+007F in a string, and JSON leaves it unescaped.
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def format_toml_key(key: str) -> str:
    return key if BARE_KEY_PATTERN.fullmatch(key) else format_toml_string(key)
