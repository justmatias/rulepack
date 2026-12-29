from dataclasses import dataclass

from .storage import ProjectStore, SourceCatalogStore
from .vcs import SourceVcs


@dataclass(frozen=True, slots=True)
class PackPorts:
    """What loading and pinning packs needs."""

    projects: ProjectStore
    sources: SourceVcs
    catalogs: SourceCatalogStore
