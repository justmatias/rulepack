from pathlib import Path
from typing import Self

from pydantic import Field

from rulepack.config import ConfigError, GitSource, read_toml_model
from rulepack.packs.catalog import CommitHash
from rulepack.utils import (
    StrictModel,
    format_toml_key,
    format_toml_string,
    write_text_atomically,
)

LOCK_HEADER = "# Written by `rulepack packs lock`. Commit this file.\n\n"
LOCK_COMMAND = "run `rulepack packs lock`"


class LockEntry(GitSource):
    commit: CommitHash = Field(
        description="Full ID of the commit the ref is pinned to.",
    )

    @property
    def pinned_commit(self) -> str:
        return self.commit

    def matches(self, source: GitSource) -> bool:
        """Whether this pin was made for the source's current git URL and ref."""
        return (self.git, self.ref) == (source.git, source.ref)


class Lock(StrictModel):
    sources: dict[str, LockEntry] = Field(
        default_factory=dict, description="Pinned git sources, by source name."
    )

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

    @classmethod
    def read(cls, path: Path) -> Self:
        if not path.is_file():
            return cls()
        return read_toml_model(path, cls)


def render_lock(lock: Lock) -> str:
    if not lock.sources:
        return LOCK_HEADER + "[sources]\n"
    blocks = [
        "\n".join([
            f"[sources.{format_toml_key(name)}]",
            f"git = {format_toml_string(entry.git)}",
            f"ref = {format_toml_string(entry.ref)}",
            f"commit = {format_toml_string(entry.commit)}",
        ])
        for name, entry in sorted(lock.sources.items())
    ]
    return LOCK_HEADER + "\n\n".join(blocks) + "\n"


def write_lock(path: Path, lock: Lock) -> None:
    """Write through a temporary file and a rename; an unchanged lock is not touched."""
    write_text_atomically(path=path, text=render_lock(lock))
