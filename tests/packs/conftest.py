import subprocess
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from tests import (
    publish_source,
    read_head_commit,
    run_git,
)


@pytest.fixture
def publish_tag(
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Publish a new source commit under a tag; return the commit."""

    def publish(tag: str) -> str:
        (source_work / "notes.md").write_text(f"{tag}\n", encoding="utf-8")
        publish_source(source_work, tmp_path / "source.git")
        run_git(source_work, "tag", tag)
        run_git(source_work, "push", "--quiet", "origin", tag)
        return read_head_commit(source_work)

    return publish


@pytest.fixture(params=["v2.0.0", "v2.0.0-rc.1"])
def newest_ref(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def lock_at_ref(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[[str], None]:
    """Point the consumer's source at a ref and lock it."""

    def lock(ref: str) -> None:
        config = consumer / ".rulepack.toml"
        config.write_text(
            config.read_text(encoding="utf-8").replace(
                'ref = "main"', f'ref = "{ref}"'
            ),
            encoding="utf-8",
        )
        completed = run_rulepack("packs", "lock", working_directory=consumer)
        assert completed.returncode == 0, completed.stderr

    return lock


@pytest.fixture
def read_project_files(consumer: Path) -> Callable[[], list[bytes]]:
    def read() -> list[bytes]:
        return [
            (consumer / name).read_bytes()
            for name in (".rulepack.toml", "rulepack.lock")
        ]

    return read


@pytest.fixture
def upgrade(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack("packs", "upgrade", *arguments, working_directory=consumer)

    return run


@pytest.fixture
def _evict_cached_source(
    lock_text: str,  # pylint: disable=unused-argument  # lock populates the cache first
    cache_directory: Path,
    tmp_path: Path,
) -> None:
    cache_directory.rename(tmp_path / "evicted-cache")


@pytest.fixture
def _push_new_source_commit(
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, tmp_path / "source.git")


@pytest.fixture
def _rewrite_source_history(
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    """Force-push main to a new root commit, so no ref points at the locked one.

    The cache's partial clone still gets the locked commit: git fetches a missing
    object from the server by its id.
    """
    run_git(source_work, "checkout", "--quiet", "--orphan", "rewritten")
    run_git(source_work, "commit", "--quiet", "-m", "rewritten")
    run_git(source_work, "push", "--quiet", "--force", "origin", "rewritten:main")
    # Otherwise a clone gets the old pack whole, unreachable commit included.
    run_git(tmp_path / "source.git", "config", "pack.allowPackReuse", "false")


@pytest.fixture
def _write_tag_object_to_lock(
    locked_consumer: Path, lock_text: str, source_work: Path
) -> None:
    """Pin the id of a tag object, which is not the id of the commit it names."""
    run_git(source_work, "tag", "--annotate", "v1.0.0", "-m", "v1.0.0")
    run_git(source_work, "push", "--quiet", "origin", "v1.0.0")
    tag_object = run_git(source_work, "rev-parse", "v1.0.0").strip()
    (locked_consumer / "rulepack.lock").write_text(
        lock_text.replace(read_head_commit(source_work), tag_object), encoding="utf-8"
    )


@pytest.fixture
def _patch_rename_to_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(_pending: Path, _destination: Path) -> Path:
        raise PermissionError("rename denied")

    monkeypatch.setattr(Path, "replace", deny)


@pytest.fixture(params=["update", "upgrade"])
def pack_change_command(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[["add", "team/python-core"], ["lock"], ["update"]], ids=" ".join
)
def lock_command(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def lock_file(consumer: Path) -> Path:
    return consumer / "rulepack.lock"


@pytest.fixture
def _write_empty_lock(lock_file: Path) -> None:
    lock_file.write_text("[sources]\n", encoding="utf-8")


@pytest.fixture
def read_text_spy() -> MagicMock:
    return create_autospec(Path.read_text, side_effect=Path.read_text)


@pytest.fixture
def _install_read_text_spy(
    read_text_spy: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "read_text", read_text_spy)


@pytest.fixture(params=["add", "remove"])
def pack_selection_command(request: pytest.FixtureRequest) -> str:
    return request.param
