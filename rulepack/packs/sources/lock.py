from pathlib import Path
from typing import Self

import tomlkit
from pydantic import Field

from rulepack.adapters.runtime import write_text_atomically
from rulepack.config import ConfigError, GitSource, read_toml_model
from rulepack.core.shared import CommitHash, StrictModel, redact_credentials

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
                f"({redact_credentials(entry.git)}@{entry.ref}); {LOCK_COMMAND}"
            )
        return entry

    @classmethod
    def read(cls, path: Path) -> Self:
        if not path.is_file():
            return cls()
        return read_toml_model(path, cls)


def render_lock(lock: Lock) -> str:
    ordered = Lock(sources=dict(sorted(lock.sources.items())))
    return LOCK_HEADER + tomlkit.dumps(ordered.model_dump())


def write_lock(path: Path, lock: Lock) -> None:
    """Write through a temporary file and a rename; an unchanged lock is not touched."""
    write_text_atomically(path=path, text=render_lock(lock))
