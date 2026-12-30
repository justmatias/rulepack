from collections.abc import Callable
from dataclasses import dataclass

from rulepack.core.shared import MonotonicClock

from .engine import RuleEngine
from .hook import HookSettingsReader, SessionStateStore
from .runtime import PhaseObserver
from .storage import ProjectStore, SourceCatalogStore
from .vcs import SourceVcs, WorkspaceVcs


@dataclass(frozen=True, slots=True)
class PackDeps:
    projects: ProjectStore
    sources: SourceVcs
    catalogs: SourceCatalogStore


@dataclass(frozen=True, slots=True)
class LintDeps:
    packs: PackDeps
    vcs: WorkspaceVcs
    engine: RuleEngine
    observe_phase: PhaseObserver


@dataclass(frozen=True, slots=True)
class HookEventDeps:
    lint: LintDeps
    state_store: SessionStateStore
    clock: MonotonicClock


@dataclass(frozen=True, slots=True)
class HookSetupDeps:
    projects: ProjectStore
    hook_files: HookSettingsReader
    is_executable_available: Callable[[str], bool]
