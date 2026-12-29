from dataclasses import dataclass

from .engine import RuleEngine
from .runtime import PhaseObserver
from .storage import ProjectStore, SourceCatalogStore
from .vcs import SourceVcs, WorkspaceVcs


@dataclass(frozen=True, slots=True)
class PackPorts:
    """What loading and pinning packs needs."""

    projects: ProjectStore
    sources: SourceVcs
    catalogs: SourceCatalogStore


@dataclass(frozen=True, slots=True)
class LintPorts:
    """What a lint scan needs."""

    packs: PackPorts
    vcs: WorkspaceVcs
    engine: RuleEngine
    observe_phase: PhaseObserver
