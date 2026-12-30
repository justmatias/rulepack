from dataclasses import dataclass
from pathlib import Path

from rulepack.core.models.packs import Manifest, SourceCatalog
from rulepack.core.ports import SourceCatalogStore
from rulepack.core.shared import CommitHash


@dataclass(frozen=True, slots=True)
class FakeSourceCatalogStore(SourceCatalogStore):
    """Sources that all hold the same catalog."""

    catalog: SourceCatalog

    def load_path_catalog(self, root: Path) -> SourceCatalog:  # pragma: no cover
        raise NotImplementedError

    def load_git_catalog(
        self, *, root: Path, url: str, commit: CommitHash
    ) -> SourceCatalog:
        return self.catalog

    def read_manifest(self, root: Path) -> Manifest:
        return self.catalog.manifest
