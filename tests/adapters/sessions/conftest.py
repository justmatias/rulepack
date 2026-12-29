import contextlib
import sqlite3
from collections.abc import Generator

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
