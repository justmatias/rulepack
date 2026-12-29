# The hook models are imported for type checkers only: `rulepack.core.ports`
# re-exports these ports, and `rulepack lint` must not load them.
from __future__ import annotations

from abc import abstractmethod
from contextlib import AbstractContextManager
from pathlib import Path

# ast-grep-ignore: no-type-checking-import
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from rulepack.core.models.hook import HarnessSetup, RawHookFileRead, SessionState


class HookSettingsReader(Protocol):
    """The agents' hook files, as bytes."""

    @abstractmethod
    def discover_raw_hook_files(
        self, *, project: Path, home: Path
    ) -> list[RawHookFileRead]:
        """Every existing project and user hook file of each supported harness."""
        ...

    @abstractmethod
    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        """The hook files of the chosen scope, then those only the other one reaches.

        A missing file reads as empty.
        """
        ...


class SessionStateTransaction(Protocol):
    """Session histories while no other hook can change them."""

    @abstractmethod
    def load(self, *, root: Path, session: str) -> SessionState:
        """The session's history of the project, empty if missing or invalid."""
        ...

    @abstractmethod
    def save(self, *, root: Path, session: str, state: SessionState) -> None:
        """Replace that history; an empty one is removed."""
        ...


class SessionStateStore(Protocol):
    """Where the findings already reported in a session are kept."""

    @abstractmethod
    def transaction(
        self, *, timeout: float
    ) -> AbstractContextManager[SessionStateTransaction]:
        """Lock the histories for as long as the context is open.

        Raises `SessionLockError` when they cannot be locked within `timeout`.
        """
        ...
