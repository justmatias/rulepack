import contextlib
import hashlib
import json
import sqlite3
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from pydantic import ValidationError

from rulepack.adapters.runtime import (
    locate_cache_root,
    prune_oldest_files,
    write_text_atomically,
)
from rulepack.core.errors import SessionLockError
from rulepack.core.models.hook import SessionState
from rulepack.core.ports import SessionStateStore, SessionStateTransaction


@dataclass(frozen=True, slots=True)
class SqliteSessionStateTransaction(SessionStateTransaction):
    """One JSON file per project and session in `directory`."""

    STATE_FILE_PREFIX: ClassVar = "rulepack-hook-state-"
    MAX_STATE_FILES: ClassVar = 128

    directory: Path

    def load(self, *, root: Path, session: str) -> SessionState:
        path = self._locate_state_path(root=root, session=session)
        try:
            # Bytes, not text: invalid UTF-8 must fail validation like malformed JSON.
            return SessionState.model_validate_json(path.read_bytes())
        except (OSError, ValidationError):
            return SessionState()

    def save(self, *, root: Path, session: str, state: SessionState) -> None:
        """Persist the state atomically, or remove its file when empty."""
        path = self._locate_state_path(root=root, session=session)
        if not state.files:
            path.unlink(missing_ok=True)
            return
        write_text_atomically(path=path, text=state.model_dump_json())
        prune_oldest_files(
            directory=path.parent,
            pattern=f"{self.STATE_FILE_PREFIX}*.json",
            keep=self.MAX_STATE_FILES,
        )

    def _locate_state_path(self, *, root: Path, session: str) -> Path:
        """File storing reported findings for one project and session."""
        key = hashlib.sha256(
            json.dumps([str(root.resolve()), session]).encode("utf-8")
        ).hexdigest()
        return self.directory / f"{self.STATE_FILE_PREFIX}{key}.json"


class SqliteSessionStateStore(SessionStateStore):
    """State files guarded by SQLite's cross-process writer lock."""

    LOCK_NAME = "rulepack-hook.lock"

    @staticmethod
    def locate_state_directory() -> Path:
        """The user's own folder for the session lock and state files.

        A folder in the shared temp directory would let one account's lock block
        another's.
        """
        return locate_cache_root() / "hook"

    @contextlib.contextmanager
    def transaction(
        self, *, timeout: float
    ) -> Generator[SqliteSessionStateTransaction, None, None]:
        """Use SQLite's cross-process writer lock for updates and pruning."""
        directory = self.locate_state_directory()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with contextlib.closing(
                sqlite3.connect(directory / self.LOCK_NAME, timeout=timeout)
            ) as lock:
                lock.execute("BEGIN IMMEDIATE")
                yield SqliteSessionStateTransaction(directory)
        except sqlite3.Error as error:
            raise SessionLockError(str(error)) from error
