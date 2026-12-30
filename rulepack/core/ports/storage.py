from abc import abstractmethod
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from rulepack.core.models.config import ProjectLocation, ResolvedConfig
from rulepack.core.models.packs import Lock, Manifest, SourceCatalog
from rulepack.core.shared import CommitHash


class ProjectStore(Protocol):
    @abstractmethod
    def locate(self, start: Path) -> ProjectLocation:
        """The project `start` belongs to, without reading its config."""
        ...

    @abstractmethod
    def resolve_config(self, *, start: Path | None = None) -> ResolvedConfig:
        """The config that applies at `start`. Every path in it is absolute."""
        ...

    @abstractmethod
    def find_user_rules(self) -> Path | None: ...

    @abstractmethod
    def filter_existing_files(self, paths: Iterable[Path]) -> list[Path]:
        """The existing regular files among `paths`, resolved and without repeats.

        Callers rely on every returned path being resolved: they compare it with
        the resolved config root without touching the file system.
        """
        ...

    @abstractmethod
    def read_source_lines(self, path: Path) -> list[str]:
        """The UTF-8 lines of `path`, or none when it cannot be read."""
        ...

    @abstractmethod
    def read_lock(self, path: Path) -> Lock:
        """The lock at `path`, or an empty one when the file is missing."""
        ...

    @abstractmethod
    def write_lock(self, path: Path, lock: Lock) -> None:
        """Replace the lock at `path`; an unchanged lock is not touched."""
        ...

    @abstractmethod
    def update_config_refs(
        self, *, config: ResolvedConfig, refs: dict[str, str]
    ) -> None:
        """Set each named source's ref in the config file, keeping its layout."""
        ...

    @abstractmethod
    def init_project(self, *, root: Path, local_checks: bool) -> list[Path]:
        """Create missing starter files under `root` without overwriting existing ones.

        Returns the files created, which is none when a config already applies.
        """
        ...


class SourceCatalogStore(Protocol):
    @abstractmethod
    def load_path_catalog(self, root: Path) -> SourceCatalog: ...

    @abstractmethod
    def load_git_catalog(
        self, *, root: Path, url: str, commit: CommitHash
    ) -> SourceCatalog: ...

    @abstractmethod
    def read_manifest(self, root: Path) -> Manifest: ...
