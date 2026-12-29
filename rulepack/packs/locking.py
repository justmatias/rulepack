import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

import tomlkit
from pydantic import Field

from rulepack.adapters.runtime import write_text_atomically
from rulepack.config import ConfigError
from rulepack.core.models.config import CONFIG_FILE_NAME, GitSource, ResolvedConfig
from rulepack.core.models.packs import Lock, LockEntry, SourceUpgrade
from rulepack.core.ports import RuleEngine, SourceVcs
from rulepack.core.shared import StrictModel

from .loading import load_pack_checks
from .sources import read_lock, write_lock

_VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class Version(StrictModel):
    """A version tag, such as `v1.2.3` or `1.2.3-rc.1`."""

    major: int = Field(description="Major version number.")
    minor: int = Field(description="Minor version number.")
    patch: int = Field(description="Patch version number.")
    is_stable: bool = Field(description="False for a prerelease.")

    @property
    def sort_key(self) -> tuple[int, int, int, bool]:
        """Comparison order, where a prerelease sorts below its stable version."""
        return self.major, self.minor, self.patch, self.is_stable

    @classmethod
    def parse(cls, tag: str) -> Self | None:
        match = _VERSION_PATTERN.fullmatch(tag)
        if match is None:
            return None
        major, minor, patch, prerelease = match.groups()
        return cls(
            major=int(major),
            minor=int(minor),
            patch=int(patch),
            is_stable=prerelease is None,
        )

    @classmethod
    def find_newest_tag(cls, *, ref: str, tags: set[str]) -> str | None:
        """The newest stable tag for `ref`, or `None` when `ref` is not a version."""
        current = cls.parse(ref)
        if current is None:
            return None
        newer = {
            tag: version.sort_key
            for tag in sorted(tags)
            if (version := cls.parse(tag))
            and version.is_stable
            and version.sort_key > current.sort_key
        }
        return max(newer, key=newer.__getitem__, default=ref)


@dataclass(frozen=True, slots=True)
class SourceLocker:
    """Pins a project's git sources in its lock file."""

    config: ResolvedConfig
    sources: SourceVcs
    engine: RuleEngine

    def lock(self) -> Lock:
        """Resolve, validate, and write the lock file; return the written lock."""
        previous = read_lock(self.config.lock_file)
        lock = Lock()
        for name, source in sorted(self._select_git_sources([]).items()):
            entry = previous.sources.get(name)
            if entry is None or not entry.matches(source):
                entry = self.sources.pin(source)
            lock.sources[name] = entry
        self._validate_lock(
            config=self.config, lock=lock, entries=lock.sources.values()
        )
        write_lock(self.config.lock_file, lock)
        return lock

    def upgrade(self, *, names: list[str], dry_run: bool) -> list[SourceUpgrade]:
        """Move the named git sources to their newest versions; return the changes."""
        git_sources = self._select_git_sources(names)
        previous = read_lock(self.config.lock_file)
        pins = self._resolve_newest_pins(git_sources=git_sources, previous=previous)
        # A ref can move in the config while the lock already pins the new one.
        moved_refs = {
            name: entry.ref
            for name, entry in pins.items()
            if entry.ref != git_sources[name].ref
        }
        changed = {
            name: entry
            for name, entry in pins.items()
            if previous.sources.get(name) != entry
        }
        lock = Lock(sources=previous.sources | changed)
        self._validate_lock(
            config=self._build_config_with_refs(moved_refs),
            lock=lock,
            entries=changed.values(),
        )
        upgrades = [
            SourceUpgrade(
                name=name,
                previous=previous.sources.get(name, git_sources[name]),
                current=pins[name],
                previous_config_ref=(
                    git_sources[name].ref if name in moved_refs else None
                ),
            )
            for name in sorted(changed.keys() | moved_refs.keys())
        ]
        if dry_run:
            return upgrades
        # Config first: after a crash, a rerun sees the old lock and reports
        # every change.
        if moved_refs:
            self._update_config_refs(moved_refs)
        if changed:
            write_lock(self.config.lock_file, lock)
        return upgrades

    def _select_git_sources(self, names: list[str]) -> dict[str, GitSource]:
        """The named git sources, or every git source when none is named."""
        git_sources = {
            name: source
            for name, source in self.config.values.sources.items()
            if isinstance(source, GitSource)
        }
        if unknown := sorted(set(names) - git_sources.keys()):
            raise ConfigError(f"no git source named {', '.join(unknown)}")
        return {name: git_sources[name] for name in names or git_sources}

    def _resolve_newest_pins(
        self, *, git_sources: dict[str, GitSource], previous: Lock
    ) -> dict[str, LockEntry]:
        """The pin each branch or version source should have after an upgrade."""
        pins: dict[str, LockEntry] = {}
        for name, source in sorted(git_sources.items()):
            refs = self.sources.read_refs(source.git)
            # git prefers a tag over a branch of the same name.
            if source.ref in refs.branches - refs.tags:
                pins[name] = self.sources.pin(source)
                continue
            newest = Version.find_newest_tag(ref=source.ref, tags=refs.tags)
            if newest is None:
                continue
            upgraded = source.model_copy(update={"ref": newest})
            locked = previous.sources.get(name)
            # A tag keeps its locked commit, even if the tag has moved since.
            if locked is not None and locked.matches(upgraded):
                pins[name] = locked
            else:
                pins[name] = self.sources.pin(upgraded)
        return pins

    def _build_config_with_refs(self, refs: dict[str, str]) -> ResolvedConfig:
        sources = self.config.values.sources.copy()
        for name, ref in refs.items():
            sources[name] = sources[name].model_copy(update={"ref": ref})
        values = self.config.values.model_copy(update={"sources": sources})
        return self.config.model_copy(update={"values": values})

    def _validate_lock(
        self, *, config: ResolvedConfig, lock: Lock, entries: Iterable[LockEntry]
    ) -> None:
        """Fetch `entries` into the cache and validate selected packs against `lock`."""
        for entry in entries:
            self.sources.fetch_commit(entry.git, entry.commit)
        load_pack_checks(
            config=config, sources=self.sources, engine=self.engine, lock=lock
        )

    def _update_config_refs(self, refs: dict[str, str]) -> None:
        path = self.config.file or self.config.root / CONFIG_FILE_NAME
        text = path.read_bytes().decode("utf-8")
        prefix = "\ufeff" if text.startswith("\ufeff") else ""
        document = tomlkit.parse(text.removeprefix(prefix))
        for name, ref in refs.items():
            document["sources"][name]["ref"] = ref
        write_text_atomically(path=path, text=prefix + document.as_string())
