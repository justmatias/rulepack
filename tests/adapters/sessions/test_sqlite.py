import sqlite3
from pathlib import Path

import pytest

from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.errors import SessionLockError
from rulepack.core.models.hook import SessionState

from .conftest import SessionStateFactory


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="missing"),
        pytest.param(b"{not-valid-json", id="malformed"),
        pytest.param(b'{"files": {"a.py": {}}}\xff', id="not-utf8"),
        pytest.param(b'{"files": {"a.py": {"key:1": 0}}}', id="invalid-count"),
    ],
)
def test_load_returns_empty_when_the_state_file_is_missing_or_invalid(
    *, tmp_path: Path, session_store: SqliteSessionStateStore, content: bytes | None
) -> None:
    path = session_store.locate_state_path(root=tmp_path, session="s")
    path.parent.mkdir(parents=True)
    if content is not None:
        path.write_bytes(content)

    with session_store.transaction(timeout=0) as states:
        assert states.load(root=tmp_path, session="s") == SessionState()


def test_save_persists_and_unlinks_when_empty(
    *,
    tmp_path: Path,
    session_store: SqliteSessionStateStore,
    session_state_factory: type[SessionStateFactory],
) -> None:
    path = session_store.locate_state_path(root=tmp_path, session="s")
    state = session_state_factory.build()
    assert state.files
    assert not path.exists()

    with session_store.transaction(timeout=0) as states:
        states.save(root=tmp_path, session="s", state=state)
        assert path.is_file()
        assert states.load(root=tmp_path, session="s") == state

        states.save(root=tmp_path, session="s", state=SessionState())

    assert not path.exists()


def test_load_keeps_history_when_the_file_has_edited_files(
    tmp_path: Path, session_store: SqliteSessionStateStore
) -> None:
    path = session_store.locate_state_path(root=tmp_path, session="s")
    path.parent.mkdir(parents=True)
    path.write_text(
        '{"files":{"a.py":{"key:1":1}},"edited_files":["a.py"]}', encoding="utf-8"
    )

    with session_store.transaction(timeout=0) as states:
        assert states.load(root=tmp_path, session="s").files == {"a.py": {"key:1": 1}}


def test_transaction_raises_when_another_connection_is_writing(
    session_store: SqliteSessionStateStore, session_lock_holder: sqlite3.Connection
) -> None:
    assert session_lock_holder.in_transaction

    with (
        pytest.raises(SessionLockError, match="database is locked"),
        session_store.transaction(timeout=0),
    ):
        pytest.fail("acquired a lock that another connection holds")

    session_lock_holder.rollback()
    with session_store.transaction(timeout=0):
        assert not session_lock_holder.in_transaction


def test_state_path_differs_when_project_or_session_differs(
    tmp_path: Path, session_store: SqliteSessionStateStore
) -> None:
    project_a = tmp_path / "a"
    project_b = tmp_path / "b"
    path = session_store.locate_state_path(root=project_a, session="s1")

    assert path != session_store.locate_state_path(root=project_a, session="s2")
    assert path != session_store.locate_state_path(root=project_b, session="s1")
