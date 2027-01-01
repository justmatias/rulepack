import os
import stat
from collections.abc import Iterator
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


@pytest.fixture(params=[False, True], ids=["before-stat", "after-stat"])
def _delete_file_during_stat(
    *,
    request: pytest.FixtureRequest,
    aged_files: list[Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stat = Path.stat
    vanishing = aged_files[0]
    looked_at: set[Path] = set()

    def stat_and_delete(path: Path, **kwargs: bool) -> os.stat_result:
        if path != vanishing or path in looked_at:
            return stat(path, **kwargs)
        looked_at.add(path)
        if request.param:
            result = stat(path, **kwargs)
            vanishing.unlink()
            return result
        vanishing.unlink()
        return stat(path, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_and_delete)


@pytest.fixture
def _fail_replace_onto_existing_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "replace", Mock(side_effect=OSError("already exists")))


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


@pytest.fixture(
    params=[stat.S_IREAD | stat.S_IWRITE, stat.S_IREAD], ids=["writable", "read-only"]
)
def existing_target(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Path]:
    target = tmp_path / "config.toml"
    target.write_bytes(b"original")
    target.chmod(request.param)
    yield target
    # Windows cannot delete a read-only file.
    target.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.fixture
def _patch_chmod_to_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """As for a file another user owns: it can be replaced but not re-moded."""
    monkeypatch.setattr(Path, "chmod", Mock(side_effect=PermissionError("not owner")))


@pytest.fixture
def open_spy(monkeypatch: pytest.MonkeyPatch) -> Mock:
    spy = Mock(wraps=os.open)
    monkeypatch.setattr(os, "open", spy)
    return spy
