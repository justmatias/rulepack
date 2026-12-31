import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource, ResolvedConfig
from rulepack.core.models.packs import Lock, LockEntry, SourceUpgrade
from rulepack.core.ports import PackDeps
from rulepack.core.shared import StrictModel

from .loading import load_pack_checks

_VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(-[0-9A-Za-z.-]+)?")


class Version(StrictModel):
    major: int
    minor: int
    patch: int
    is_stable: bool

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
    config: ResolvedConfig
    deps: PackDeps

    def lock(self) -> Lock:
        previous = self.deps.projects.read_lock(self.config.lock_file)
        lock = Lock(
            sources=self._build_lock_entries(
                git_sources=self._select_git_sources([]), previous=previous
            )
        )
        self._validate_lock(
            config=self.config, lock=lock, entries=lock.sources.values()
        )
        self.deps.projects.write_lock(self.config.lock_file, lock)
        return lock

    def upgrade(self, *, names: list[str], dry_run: bool) -> list[SourceUpgrade]:
        moving = self._select_git_sources(names)
        git_sources = self._select_git_sources([])
        previous = self.deps.projects.read_lock(self.config.lock_file)
        pins = self._resolve_newest_pins(git_sources=moving, previous=previous)
        staying = {
            name: source for name, source in git_sources.items() if name not in moving
        }
        kept = self._build_lock_entries(git_sources=staying, previous=previous)
        lock = Lock(sources=kept | pins)
        # A ref can move in the config while the lock already pins the new one.
        moved_refs = {
            name: entry.ref
            for name, entry in pins.items()
            if entry.ref != git_sources[name].ref
        }
        changed = {
            name: entry
            for name, entry in lock.sources.items()
            if previous.sources.get(name) != entry
        }
        removed = previous.sources.keys() - lock.sources.keys()
        self._validate_lock(
            config=self._build_config_with_refs(moved_refs),
            lock=lock,
            entries=changed.values(),
        )
        upgrades = [
            SourceUpgrade(
                name=name,
                previous=previous.sources.get(name) or git_sources[name],
                current=lock.sources.get(name),
                previous_config_ref=(
                    git_sources[name].ref if name in moved_refs else None
                ),
            )
            for name in sorted(changed.keys() | moved_refs.keys() | removed)
        ]
        if dry_run:
            return upgrades
        # Config first: after a crash, a rerun sees the old lock and reports
        # every change.
        if moved_refs:
            self.deps.projects.update_config_refs(config=self.config, refs=moved_refs)
        if lock != previous:
            self.deps.projects.write_lock(self.config.lock_file, lock)
        return upgrades

    def _select_git_sources(self, names: list[str]) -> dict[str, GitSource]:
        git_sources = {
            name: source
            for name, source in self.config.values.sources.items()
            if isinstance(source, GitSource)
        }
        if unknown := sorted(set(names) - git_sources.keys()):
            raise ConfigError(f"no git source named {', '.join(unknown)}")
        return {name: git_sources[name] for name in names or git_sources}

    def _build_lock_entries(
        self, *, git_sources: dict[str, GitSource], previous: Lock
    ) -> dict[str, LockEntry]:
        entries: dict[str, LockEntry] = {}
        for name, source in sorted(git_sources.items()):
            entry = previous.sources.get(name)
            if entry is None or not entry.matches(source):
                entry = self.deps.sources.pin(source)
            entries[name] = entry
        return entries

    def _resolve_newest_pins(
        self, *, git_sources: dict[str, GitSource], previous: Lock
    ) -> dict[str, LockEntry]:
        branch_pins: dict[str, LockEntry] = {}
        tagged_sources: dict[str, GitSource] = {}
        for name, source in sorted(git_sources.items()):
            refs = self.deps.sources.read_refs(source.git)
            # git prefers a tag over a branch of the same name.
            if source.ref in refs.branches - refs.tags:
                branch_pins[name] = self.deps.sources.pin(source)
                continue
            newest = Version.find_newest_tag(ref=source.ref, tags=refs.tags)
            # A commit or any other tag has no newer version to move to.
            tagged_sources[name] = source.model_copy(
                update={"ref": newest or source.ref}
            )
        # A tag keeps its locked commit, even if the tag has moved since.
        return branch_pins | self._build_lock_entries(
            git_sources=tagged_sources, previous=previous
        )

    def _build_config_with_refs(self, refs: dict[str, str]) -> ResolvedConfig:
        sources = self.config.values.sources.copy()
        for name, ref in refs.items():
            sources[name] = sources[name].model_copy(update={"ref": ref})
        values = self.config.values.model_copy(update={"sources": sources})
        return self.config.model_copy(update={"values": values})

    def _validate_lock(
        self, *, config: ResolvedConfig, lock: Lock, entries: Iterable[LockEntry]
    ) -> None:
        for entry in entries:
            self.deps.sources.fetch_commit(entry.git, entry.commit)
        load_pack_checks(config=config, deps=self.deps, lock=lock)
