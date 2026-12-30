import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.errors import SessionLockError
from rulepack.core.models.hook import SessionState

from .conftest import SessionStateFactory


def test_load_returns_empty_when_the_state_file_is_missing(
    *, tmp_path: Path, session_store: SqliteSessionStateStore, state_path: Path
) -> None:
    assert not state_path.exists()

    with session_store.transaction(timeout=0) as states:
        assert states.load(root=tmp_path, session="s") == SessionState()


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"{not-valid-json", id="malformed"),
        pytest.param(b'{"files": {"a.py": {}}}\xff', id="not-utf8"),
        pytest.param(b'{"files": {"a.py": {"key:1": 0}}}', id="invalid-count"),
    ],
)
def test_load_returns_empty_when_the_state_file_is_invalid(
    *,
    tmp_path: Path,
    session_store: SqliteSessionStateStore,
    state_path: Path,
    content: bytes,
) -> None:
    state_path.parent.mkdir(parents=True)
    state_path.write_bytes(content)
    assert state_path.is_file()

    with session_store.transaction(timeout=0) as states:
        assert states.load(root=tmp_path, session="s") == SessionState()


def test_save_replaces_the_state_file_when_it_is_invalid(
    *,
    tmp_path: Path,
    session_store: SqliteSessionStateStore,
    session_state_factory: type[SessionStateFactory],
    state_path: Path,
) -> None:
    state_path.parent.mkdir(parents=True)
    state_path.write_bytes(b"{not-valid-json")
    assert state_path.is_file()

    with session_store.transaction(timeout=0) as states:
        state = session_state_factory.build()
        states.save(root=tmp_path, session="s", state=state)
        assert states.load(root=tmp_path, session="s") == state


def test_save_persists_and_unlinks_when_empty(
    *,
    tmp_path: Path,
    session_store: SqliteSessionStateStore,
    session_state_factory: type[SessionStateFactory],
    state_path: Path,
) -> None:
    state = session_state_factory.build()
    assert state.files
    assert not state_path.exists()

    with session_store.transaction(timeout=0) as states:
        states.save(root=tmp_path, session="s", state=state)
        assert state_path.is_file()
        assert states.load(root=tmp_path, session="s") == state

        states.save(root=tmp_path, session="s", state=SessionState())

    assert not state_path.exists()


def test_load_keeps_history_when_the_file_has_edited_files(
    *, tmp_path: Path, session_store: SqliteSessionStateStore, state_path: Path
) -> None:
    state_path.parent.mkdir(parents=True)
    state_path.write_text(
        '{"files":{"a.py":{"key:1":1}},"edited_files":["a.py"]}', encoding="utf-8"
    )
    assert state_path.is_file()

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


def test_load_returns_history_when_the_project_and_session_match_the_save(
    tmp_path: Path, session_store: SqliteSessionStateStore
) -> None:
    project_a = tmp_path / "a"
    project_b = tmp_path / "b"
    state = SessionState(files={"a.py": {"key:1": 1}})

    with session_store.transaction(timeout=0) as states:
        assert not states.load(root=project_a, session="s1").files
        states.save(root=project_a, session="s1", state=state)

        assert states.load(root=project_a, session="s1") == state
        assert not states.load(root=project_a, session="s2").files
        assert not states.load(root=project_b, session="s1").files


def test_history_survives_when_another_process_saved_it(
    *,
    tmp_path: Path,
    session_store: SqliteSessionStateStore,
    save_state_in_new_process: Callable[[], subprocess.CompletedProcess[str]],
) -> None:
    with session_store.transaction(timeout=0) as states:
        assert not states.load(root=tmp_path, session="s").files

    saved = save_state_in_new_process()

    assert saved.returncode == 0, saved.stderr
    with session_store.transaction(timeout=0) as states:
        assert states.load(root=tmp_path, session="s").files == {"a.py": {"key:1": 1}}


def test_another_process_is_locked_out_when_a_transaction_is_open(
    *,
    session_store: SqliteSessionStateStore,
    save_state_in_new_process: Callable[[], subprocess.CompletedProcess[str]],
    state_path: Path,
) -> None:
    with session_store.transaction(timeout=0):
        blocked = save_state_in_new_process()

    assert blocked.returncode != 0
    assert "database is locked" in blocked.stderr
    assert not state_path.exists()
    assert save_state_in_new_process().returncode == 0
    assert state_path.is_file()


def test_transaction_raises_when_the_lock_file_is_unusable(
    session_store: SqliteSessionStateStore, unusable_lock_reason: str
) -> None:
    with (
        pytest.raises(SessionLockError, match=unusable_lock_reason),
        session_store.transaction(timeout=0),
    ):
        pytest.fail("opened an unusable lock")


@pytest.mark.usefixtures("_block_shared_temp_lock")
def test_transaction_opens_when_a_shared_temp_lock_is_blocked(
    session_store: SqliteSessionStateStore, tmp_path: Path
) -> None:
    assert (tmp_path / session_store.LOCK_NAME).is_dir()
    assert not session_store.locate_state_directory().exists()

    with session_store.transaction(timeout=0):
        assert session_store.locate_state_directory().is_dir()
