import os
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def pending(tmp_path: Path) -> Path:
    directory = tmp_path / "pending"
    directory.mkdir()
    return directory


@pytest.fixture
def aged_files(tmp_path: Path) -> list[Path]:
    created: list[Path] = []
    for index in range(5):
        candidate = tmp_path / f"entry-{index}.json"
        candidate.write_text("{}", encoding="utf-8")
        os.utime(candidate, (1000 + index, 1000 + index))
        created.append(candidate)
    return created


@pytest.fixture
def _fail_replace_onto_existing_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "replace", Mock(side_effect=OSError("already exists")))


@pytest.fixture
def _hide_git_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report every `.git` as missing: the temporary folder may sit in a checkout."""
    exists = Path.exists

    def exists_unless_git(path: Path) -> bool:
        return path.name != ".git" and exists(path)

    monkeypatch.setattr(Path, "exists", exists_unless_git)


@pytest.fixture(params=["relative-cache", "", None], ids=["relative", "empty", "unset"])
def _set_unusable_cache_home(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.param is None:
        monkeypatch.delenv("XDG_CACHE_HOME")
        return
    monkeypatch.setenv("XDG_CACHE_HOME", request.param)


@pytest.fixture
def _set_git_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_GIT_TIMEOUT", "12.5")
