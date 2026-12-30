import contextlib
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.models.hook import SessionState


@register_fixture
class SessionStateFactory(ModelFactory[SessionState]):
    pass


@pytest.fixture
def session_store() -> SqliteSessionStateStore:
    return SqliteSessionStateStore()


@pytest.fixture
def state_path(tmp_path: Path, session_store: SqliteSessionStateStore) -> Path:
    """The state file of tmp_path and session `s`, named as releases have named it."""
    identity = json.dumps([str(tmp_path.resolve()), "s"]).encode("utf-8")
    name = f"rulepack-hook-state-{hashlib.sha256(identity).hexdigest()}.json"
    return session_store.locate_state_directory() / name


@pytest.fixture
def session_lock_holder(
    session_store: SqliteSessionStateStore,
) -> Generator[sqlite3.Connection, None, None]:
    """Another connection in the middle of writing, as a concurrent hook is."""
    directory = session_store.locate_state_directory()
    directory.mkdir(parents=True)
    with contextlib.closing(
        sqlite3.connect(directory / session_store.LOCK_NAME)
    ) as holder:
        holder.execute("BEGIN IMMEDIATE")
        yield holder


SAVE_STATE_SCRIPT = """
import sys
from pathlib import Path
from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.models.hook import SessionState

with SqliteSessionStateStore().transaction(timeout=0) as states:
    state = SessionState(files={"a.py": {"key:1": 1}})
    states.save(root=Path(sys.argv[1]), session="s", state=state)
"""


@pytest.fixture
def save_state_in_new_process(
    tmp_path: Path,
) -> Callable[[], subprocess.CompletedProcess[str]]:
    """Save one finding for tmp_path and session `s` from another process."""

    def save() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", SAVE_STATE_SCRIPT, str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )

    return save


@pytest.fixture(
    params=[
        pytest.param((None, "unable to open database file"), id="unopenable"),
        pytest.param(("not a database " * 100, "not a database"), id="damaged"),
    ]
)
def unusable_lock_reason(
    request: pytest.FixtureRequest, session_store: SqliteSessionStateStore
) -> str:
    """Put a directory or other data where the lock belongs; return the reason."""
    content, reason = request.param
    directory = session_store.locate_state_directory()
    directory.mkdir(parents=True)
    if content is None:
        (directory / session_store.LOCK_NAME).mkdir()
    else:
        (directory / session_store.LOCK_NAME).write_text(content, encoding="utf-8")
    return reason


@pytest.fixture
def _block_shared_temp_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put an unopenable lock in the temp directory, as another account's lock is."""
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    (tmp_path / SqliteSessionStateStore.LOCK_NAME).mkdir()
