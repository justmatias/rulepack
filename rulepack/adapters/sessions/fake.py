import contextlib
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.hook import SessionState
from rulepack.core.ports import SessionStateStore, SessionStateTransaction


@dataclass(frozen=True, slots=True)
class FakeSessionStateTransaction(SessionStateTransaction):
    states: dict[tuple[Path, str], SessionState]
    events: list[str]
    save_errors: dict[Path, OSError]

    def load(self, *, root: Path, session: str) -> SessionState:
        self.events.append("load")
        state = self.states.get((root, session))
        return SessionState() if state is None else state.model_copy(deep=True)

    def save(self, *, root: Path, session: str, state: SessionState) -> None:
        self.events.append("save")
        if error := self.save_errors.get(root):
            raise error
        key = (root, session)
        if not state.files:
            self.states.pop(key, None)
            return
        self.states[key] = state.model_copy(deep=True)


@dataclass(slots=True)
class FakeSessionStateStore(SessionStateStore):
    states: dict[tuple[Path, str], SessionState] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    save_errors: dict[Path, OSError] = field(default_factory=dict)

    @contextlib.contextmanager
    def transaction(
        self, *, timeout: float
    ) -> Generator[FakeSessionStateTransaction, None, None]:
        self.events.append("open")
        try:
            yield FakeSessionStateTransaction(
                states=self.states,
                events=self.events,
                save_errors=self.save_errors,
            )
        finally:
            self.events.append("close")
