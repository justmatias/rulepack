import json
import re

BARE_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def format_toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def format_toml_key(key: str) -> str:
    return key if BARE_KEY_PATTERN.fullmatch(key) else format_toml_string(key)
