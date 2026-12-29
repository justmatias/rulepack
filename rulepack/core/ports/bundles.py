from collections.abc import Callable
from dataclasses import dataclass

from rulepack.core.shared import MonotonicClock

from .engine import RuleEngine
from .hook import HookSettingsReader, SessionStateStore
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


@dataclass(frozen=True, slots=True)
class HookEventPorts:
    """What a hook event's scan and report need."""

    lint: LintPorts
    state_store: SessionStateStore
    clock: MonotonicClock


@dataclass(frozen=True, slots=True)
class HookSetupPorts:
    """What installing, removing and checking hooks need."""

    projects: ProjectStore
    hook_files: HookSettingsReader
    is_executable_available: Callable[[str], bool]
