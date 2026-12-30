from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import (
    CONFIG_FILE_NAME,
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
    git_roots: set[Path] = field(default_factory=set)
    user_rules: Path | None = None
    files: dict[Path, str] = field(default_factory=dict)
    locks: dict[Path, Lock] = field(default_factory=dict)

    def locate(self, start: Path) -> ProjectLocation:
        return ProjectLocation.find(
            start=start, is_git_root=self._is_git_root, is_file=self._is_file
        )

    def resolve_config(self, *, start: Path | None = None) -> ResolvedConfig:
        if start is None:  # pragma: no cover
            raise ValueError("start is required")
        location = self.locate(start)
        if location.config_file is None:
            return ResolvedConfig(
                root=location.root,
                git_root=location.git_root,
                file=None,
                lock_file=location.root / LOCK_FILE_NAME,
                values=ProjectConfig(),
            )
        config = self.configs[location.root]
        if isinstance(config, ConfigError):
            raise config
        return config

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

    def _is_git_root(self, directory: Path) -> bool:
        return directory in self.git_roots or any(
            isinstance(config, ResolvedConfig) and config.git_root == directory
            for config in self.configs.values()
        )

    def _is_file(self, path: Path) -> bool:
        return path.name == CONFIG_FILE_NAME and path.parent in self.configs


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
