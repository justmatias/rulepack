import contextlib
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.hook import SessionState
from rulepack.core.ports import SessionStateStore, SessionStateTransaction


@dataclass(frozen=True, slots=True)
class FakeSessionStateTransaction(SessionStateTransaction):
    states: dict[tuple[Path, str], SessionState]

    def load(self, *, root: Path, session: str) -> SessionState:
        return self.states.get((root, session), SessionState())

    def save(self, *, root: Path, session: str, state: SessionState) -> None:
        self.states[root, session] = state


@dataclass(frozen=True, slots=True)
class FakeSessionStateStore(SessionStateStore):
    """Session histories kept in memory."""

    states: dict[tuple[Path, str], SessionState] = field(default_factory=dict)

    @contextlib.contextmanager
    def transaction(
        self, *, timeout: float
    ) -> Generator[FakeSessionStateTransaction, None, None]:
        yield FakeSessionStateTransaction(self.states)
