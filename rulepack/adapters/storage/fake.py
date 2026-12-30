from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import (
    LOCK_FILE_NAME,
    ProjectConfig,
    ProjectLocation,
    ResolvedConfig,
)
from rulepack.core.models.packs import Lock, Manifest, SourceCatalog
from rulepack.core.ports import ProjectStore, SourceCatalogStore
from rulepack.core.shared import CommitHash


@dataclass(slots=True)
class FakeProjectStore(ProjectStore):
    configs: dict[Path, ResolvedConfig | ConfigError] = field(default_factory=dict)
    locations: dict[Path, ProjectLocation] = field(default_factory=dict)
    user_rules: Path | None = None
    files: dict[Path, str] = field(default_factory=dict)
    locks: dict[Path, Lock] = field(default_factory=dict)
    lock_writes: int = 0
    config_ref_updates: int = 0

    @staticmethod
    def _find_nearest[T](mapping: dict[Path, T], start: Path) -> T | None:
        for directory in (start, *start.parents):
            if directory in mapping:
                return mapping[directory]
        return None

    def locate(self, start: Path) -> ProjectLocation:
        if location := self._find_nearest(self.locations, start):
            return location
        config = self._find_nearest(self.configs, start)
        if isinstance(config, ResolvedConfig):
            return ProjectLocation(
                root=config.root, config_file=config.file, git_root=config.git_root
            )
        return ProjectLocation(root=start, config_file=None, git_root=None)

    def resolve_config(self, *, start: Path | None = None) -> ResolvedConfig:
        assert start is not None
        entry = self._find_nearest(self.configs, start)
        if isinstance(entry, ConfigError):
            raise entry
        if entry is not None:
            return entry
        return ResolvedConfig(
            root=start,
            git_root=None,
            file=None,
            lock_file=start / LOCK_FILE_NAME,
            values=ProjectConfig(),
        )

    def find_user_rules(self) -> Path | None:
        return self.user_rules

    def filter_existing_files(self, paths: Iterable[Path]) -> list[Path]:
        return [path for path in dict.fromkeys(paths) if path in self.files]

    def read_source_lines(self, path: Path) -> list[str]:
        content = self.files.get(path)
        return [] if content is None else content.splitlines()

    def read_lock(self, path: Path) -> Lock:
        lock = self.locks.get(path)
        return Lock() if lock is None else lock.model_copy(deep=True)

    def write_lock(self, path: Path, lock: Lock) -> None:
        self.locks[path] = lock.model_copy(deep=True)
        self.lock_writes += 1

    def update_config_refs(
        self, *, config: ResolvedConfig, refs: dict[str, str]
    ) -> None:
        sources = dict(config.values.sources)
        for name, ref in refs.items():
            sources[name] = sources[name].model_copy(update={"ref": ref})
        values = config.values.model_copy(update={"sources": sources})
        self.configs[config.root] = config.model_copy(update={"values": values})
        self.config_ref_updates += 1

    def init_project(
        self, *, root: Path, local_checks: bool
    ) -> list[Path]:  # pragma: no cover
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class FakeSourceCatalogStore(SourceCatalogStore):
    catalog: SourceCatalog

    def load_path_catalog(self, root: Path) -> SourceCatalog:
        return self.catalog

    def load_git_catalog(
        self, *, root: Path, url: str, commit: CommitHash
    ) -> SourceCatalog:
        return self.catalog

    def read_manifest(self, root: Path) -> Manifest:
        return self.catalog.manifest
