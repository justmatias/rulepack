import tomllib
from collections.abc import Collection
from pathlib import Path

import tomlkit
from pydantic import Field, ValidationError

from rulepack.config import ConfigError, GitSource, StrictModel
from rulepack.utils import write_text_atomically

LOCK_HEADER = "# Written by `rulepack packs lock`. Commit this file.\n\n"
LOCK_COMMAND = "run `rulepack packs lock`"


class LockEntry(StrictModel):
    git: str
    ref: str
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

    def without(self, names: Collection[str]) -> "Lock":
        return Lock(
            sources={
                name: entry for name, entry in self.sources.items() if name not in names
            }
        )


def read_lock(path: Path) -> Lock:
    if not path.is_file():
        return Lock()
    try:
        return Lock.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, ValidationError) as error:
        raise ConfigError(f"{path}: {error}") from error


def render_lock(lock: Lock) -> str:
    sources = {name: lock.sources[name].model_dump() for name in sorted(lock.sources)}
    return LOCK_HEADER + tomlkit.dumps({"sources": sources})


def write_lock(path: Path, lock: Lock) -> None:
    """Write through a temporary file and a rename; an unchanged lock is not touched."""
    write_text_atomically(path=path, text=render_lock(lock))
