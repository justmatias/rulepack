from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.config import ProjectLocation, ResolvedConfig
from rulepack.core.models.packs import Lock, Manifest, SourceCatalog
from rulepack.core.ports import ProjectStore, SourceCatalogStore
from rulepack.core.shared import CommitHash


@dataclass(frozen=True, slots=True)
class FakeProjectStore(ProjectStore):
    """Lock files and config refs kept in memory.

    Only the methods that tests call are filled in.
    """

    locks: dict[Path, Lock] = field(default_factory=dict)
    updated_refs: dict[str, str] = field(default_factory=dict)

    def read_lock(self, path: Path) -> Lock:
        return self.locks.get(path, Lock())

    def write_lock(self, path: Path, lock: Lock) -> None:
        self.locks[path] = lock

    def update_config_refs(
        self, *, config: ResolvedConfig, refs: dict[str, str]
    ) -> None:
        self.updated_refs.update(refs)

    def locate(self, start: Path) -> ProjectLocation:  # pragma: no cover
        raise NotImplementedError

    def resolve_config(
        self, *, start: Path | None = None
    ) -> ResolvedConfig:  # pragma: no cover
        raise NotImplementedError

    def find_user_rules(self) -> Path | None:  # pragma: no cover
        raise NotImplementedError

    def filter_existing_files(
        self, paths: Iterable[Path]
    ) -> list[Path]:  # pragma: no cover
        raise NotImplementedError

    def read_source_lines(self, path: Path) -> list[str]:  # pragma: no cover
        raise NotImplementedError

    def init_project(
        self, *, root: Path, local_checks: bool
    ) -> list[Path]:  # pragma: no cover
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class FakeSourceCatalogStore(SourceCatalogStore):
    """Sources that all hold the same catalog."""

    catalog: SourceCatalog

    def load_path_catalog(self, root: Path) -> SourceCatalog:
        return self.catalog

    def load_git_catalog(
        self, *, root: Path, url: str, commit: CommitHash
    ) -> SourceCatalog:
        return self.catalog

    def read_manifest(self, root: Path) -> Manifest:
        return self.catalog.manifest
