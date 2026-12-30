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
    projects: ProjectStore
    sources: SourceVcs
    catalogs: SourceCatalogStore


@dataclass(frozen=True, slots=True)
class LintPorts:
    packs: PackPorts
    vcs: WorkspaceVcs
    engine: RuleEngine
    observe_phase: PhaseObserver


@dataclass(frozen=True, slots=True)
class HookEventPorts:
    lint: LintPorts
    state_store: SessionStateStore
    clock: MonotonicClock


@dataclass(frozen=True, slots=True)
class HookSetupPorts:
    projects: ProjectStore
    hook_files: HookSettingsReader
    is_executable_available: Callable[[str], bool]
