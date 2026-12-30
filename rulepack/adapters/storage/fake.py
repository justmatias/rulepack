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

    def _find_git_root(self, start: Path) -> Path | None:
        git_roots = {
            entry.git_root
            for entry in (*self.locations.values(), *self.configs.values())
            if not isinstance(entry, ConfigError) and entry.git_root is not None
        }
        return next(
            (
                directory
                for directory in (start, *start.parents)
                if directory in git_roots
            ),
            None,
        )

    def _search_directories(self, start: Path) -> tuple[Path | None, list[Path]]:
        git_root = self._find_git_root(start)
        boundary = git_root or start
        directories = [
            directory
            for directory in (start, *start.parents)
            if directory.is_relative_to(boundary)
        ]
        return git_root, directories

    def locate(self, start: Path) -> ProjectLocation:
        git_root, directories = self._search_directories(start)
        for directory in directories:
            if directory in self.locations:
                return self.locations[directory]
            entry = self.configs.get(directory)
            if isinstance(entry, ResolvedConfig):
                return ProjectLocation(
                    root=entry.root, config_file=entry.file, git_root=entry.git_root
                )
        return ProjectLocation(
            root=git_root or start, config_file=None, git_root=git_root
        )

    def resolve_config(self, *, start: Path | None = None) -> ResolvedConfig:
        if start is None:  # pragma: no cover
            raise ValueError("start is required")
        git_root, directories = self._search_directories(start)
        for directory in directories:
            entry = self.configs.get(directory)
            if isinstance(entry, ConfigError):
                raise entry
            if entry is not None:
                return entry
        root = git_root or start
        return ResolvedConfig(
            root=root,
            git_root=git_root,
            file=None,
            lock_file=root / LOCK_FILE_NAME,
            values=ProjectConfig(),
        )

    def find_user_rules(self) -> Path | None:
        return self.user_rules

    def filter_existing_files(self, paths: Iterable[Path]) -> list[Path]:
        existing = {path.resolve() for path in self.files}
        resolved = dict.fromkeys(path.resolve() for path in paths)
        return [path for path in resolved if path in existing]

    def read_source_lines(self, path: Path) -> list[str]:
        content = self.files.get(path)
        return [] if content is None else content.splitlines()

    def read_lock(self, path: Path) -> Lock:
        lock = self.locks.get(path)
        return Lock() if lock is None else lock.model_copy(deep=True)

    def write_lock(self, path: Path, lock: Lock) -> None:
        self.locks[path] = lock.model_copy(deep=True)

    def update_config_refs(
        self, *, config: ResolvedConfig, refs: dict[str, str]
    ) -> None:
        sources = dict(config.values.sources)
        for name, ref in refs.items():
            sources[name] = sources[name].model_copy(update={"ref": ref})
        values = config.values.model_copy(update={"sources": sources})
        self.configs[config.root] = config.model_copy(update={"values": values})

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
