import json
import re
from pathlib import Path

from pydantic import Field, ValidationError

from rulepack.config import ConfigError, GitSource, StrictModel, read_toml
from rulepack.utils import write_text_atomically

LOCK_HEADER = "# Written by `rulepack packs lock`. Commit this file.\n\n"
LOCK_COMMAND = "run `rulepack packs lock`"
BARE_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class LockEntry(GitSource):
    commit: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")

    def matches(self, source: GitSource) -> bool:
        """Whether this pin was made for the source's current git URL and ref."""
        return (self.git, self.ref) == (source.git, source.ref)


class Lock(StrictModel):
    sources: dict[str, LockEntry] = Field(default_factory=dict)

    def pin_for(self, name: str, source: GitSource) -> LockEntry:
        """The pin for `name`, valid only for the source's current git URL and ref."""
        entry = self.sources.get(name)
        if entry is None:
            raise ConfigError(f"source {name!r} is not in the lock; {LOCK_COMMAND}")
        if not entry.matches(source):
            raise ConfigError(
                f"source {name!r} changed since it was locked "
                f"({entry.git}@{entry.ref}); {LOCK_COMMAND}"
            )
        return entry


def read_lock(path: Path) -> Lock:
    if not path.is_file():
        return Lock()
    try:
        return Lock.model_validate(read_toml(path))
    except ValidationError as error:
        raise ConfigError(f"{path}: {error}") from error


def _format_toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _format_toml_key(key: str) -> str:
    return key if BARE_KEY_PATTERN.fullmatch(key) else _format_toml_string(key)


def render_lock(lock: Lock) -> str:
    if not lock.sources:
        return LOCK_HEADER + "[sources]\n"
    blocks = [
        "\n".join([
            f"[sources.{_format_toml_key(name)}]",
            f"git = {_format_toml_string(entry.git)}",
            f"ref = {_format_toml_string(entry.ref)}",
            f"commit = {_format_toml_string(entry.commit)}",
        ])
        for name, entry in sorted(lock.sources.items())
    ]
    return LOCK_HEADER + "\n\n".join(blocks) + "\n"


def write_lock(path: Path, lock: Lock) -> None:
    """Write through a temporary file and a rename; an unchanged lock is not touched."""
    write_text_atomically(path=path, text=render_lock(lock))
