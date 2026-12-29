import contextlib
import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from rulepack.adapters.runtime import (
    locate_cache_root,
    prune_oldest_files,
    resolve_inside,
    write_text_atomically,
)
from rulepack.core.errors import ConfigError
from rulepack.core.models.packs import Manifest, SourceCatalog
from rulepack.core.ports import RuleEngine, SourceCatalogStore
from rulepack.core.shared import CommitHash

from .toml import read_toml_model

MANIFEST_FILE_NAME = "packs.toml"
# Bump when a change to loading or to the models makes stored catalogs wrong.
CATALOG_FORMAT = 3
MAX_CATALOG_ENTRIES = 32


@dataclass(frozen=True, slots=True)
class FilesystemCatalogStore(SourceCatalogStore):
    """Pack sources in local folders, with a JSON cache for locked commits."""

    # Called when checks are read, so listing manifests never loads the engine.
    load_engine: Callable[[], RuleEngine]

    def load_path_catalog(self, root: Path) -> SourceCatalog:
        return self._build_catalog(root=root)

    def load_git_catalog(
        self, *, root: Path, url: str, commit: CommitHash
    ) -> SourceCatalog:
        """A missing or damaged cache entry is rebuilt, and the cache never fails
        the caller.
        """
        path = self._locate_catalog_path(url=url, commit=commit)
        with contextlib.suppress(OSError, ValueError):
            cached = SourceCatalog.model_validate_json(path.read_bytes())
            with contextlib.suppress(OSError):
                os.utime(path)
            return cached
        catalog = self._build_catalog(root=root, commit=commit)
        with contextlib.suppress(OSError, ValueError):
            payload = catalog.model_dump_json(exclude_unset=True)
            # YAML holds values JSON changes, such as non-string keys and NaN.
            if SourceCatalog.model_validate_json(payload) == catalog:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_text_atomically(path=path, text=payload)
                prune_oldest_files(
                    directory=path.parent, pattern="*.json", keep=MAX_CATALOG_ENTRIES
                )
        return catalog

    def read_manifest(self, root: Path) -> Manifest:
        path = resolve_inside(
            root=root, relative=Path(MANIFEST_FILE_NAME), field_label=MANIFEST_FILE_NAME
        )
        if not path.is_file():
            raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
        return read_toml_model(path, Manifest)

    def _build_catalog(
        self, *, root: Path, commit: CommitHash | None = None
    ) -> SourceCatalog:
        """The packs.toml and discovered checks of the source checked out at `root`."""
        return SourceCatalog(
            root=root,
            manifest=self.read_manifest(root),
            discovered=self.load_engine().discover_source_checks(root=root).checks,
            commit=commit,
        )

    @staticmethod
    def _locate_catalog_path(*, url: str, commit: str) -> Path:
        # The raw METADATA names the version. `metadata.version` would parse it with
        # `email`, an import that costs more than a cache hit saves.
        release = metadata.distribution("rulepack").read_text("METADATA")
        key = json.dumps([url, commit, release, CATALOG_FORMAT])
        name = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return locate_cache_root() / "catalogs" / f"{name}.json"
