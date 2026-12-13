import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.config import ConfigError
from rulepack.packs import fetch
from rulepack.utils.settings import RuntimeSettings
from tests import read_head_commit, run_git


def test_fetch_clone_keeps_the_other_clone_when_a_parallel_run_finished_first(
    *, source_url: str, source_work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replace = Path.replace

    def publish_after_another_clone(pending: Path, destination: Path) -> Path:
        winner = pending.with_name("winner")
        shutil.copytree(pending, winner)
        (winner / "winner-marker").touch()
        replace(winner, destination)
        return replace(pending, destination)

    monkeypatch.setattr(Path, "replace", publish_after_another_clone)

    clone = fetch.fetch_clone(source_url)

    assert read_head_commit(clone) == read_head_commit(source_work)
    assert (clone / "winner-marker").is_file()
    assert list(clone.parent.iterdir()) == [clone]


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_fetch_clone_leaves_nothing_behind_when_the_rename_fails(
    source_url: str, cache_directory: Path
) -> None:
    with pytest.raises(PermissionError, match="rename denied"):
        fetch.fetch_clone(source_url)

    assert not list(cache_directory.glob("*/*"))


@pytest.mark.usefixtures("_change_to_source_parent")
def test_clone_succeeds_when_the_repository_path_starts_with_a_dash(
    fresh_repository: Path, cache_directory: Path
) -> None:
    source = fresh_repository.rename(fresh_repository.with_name("--source"))
    assert not cache_directory.exists()

    clone = fetch.fetch_clone(source.name)

    assert read_head_commit(clone) == read_head_commit(source)


def test_read_commit_id_resolves_the_commit_when_the_ref_starts_with_a_dash(
    fresh_repository: Path,
) -> None:
    run_git(fresh_repository, "update-ref", "refs/heads/--topic", "HEAD")

    assert fetch.read_commit_id(fresh_repository, "--topic") == read_head_commit(
        fresh_repository
    )


def test_fetch_clone_times_out_when_clone_stalls(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float | None]],
) -> None:
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        fetch.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git clone ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert not list(cache_directory.glob("*/*"))


def test_fetch_clone_times_out_when_fetch_stalls(
    source_url: str, install_stalled_git: Callable[[], list[float | None]]
) -> None:
    fetch.fetch_clone(source_url)
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        fetch.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git fetch ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)


def test_packs_lock_fails_with_timeout_error_when_git_stalls(
    *,
    consumer: Path,
    source_url: str,
    install_stalled_git: Callable[[], list[float | None]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    timeouts = install_stalled_git()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 2
    assert "git clone" in completed.stderr
    assert source_url in completed.stderr
    assert "timed out" in completed.stderr
    assert timeouts[0] == pytest.approx(0.05)
    assert not (consumer / "rulepack.lock").exists()


@pytest.mark.usefixtures("_set_git_timeout")
def test_runtime_settings_reads_git_timeout_when_env_is_set() -> None:
    assert RuntimeSettings().RULEPACK_GIT_TIMEOUT == pytest.approx(12.5)


def test_run_git_timeout_returns_promptly_when_child_holds_pipes_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = tmp_path / "git_with_pipe_child.py"
    stub.write_text(
        "import subprocess, sys, threading\n"
        "child = subprocess.Popen([sys.executable, '-c', "
        "'import threading; threading.Event().wait(30)'])\n"
        "threading.Event().wait(30)\n",
        encoding="utf-8",
    )
    real_popen = subprocess.Popen

    def popen_with_stub(
        command: list[str], **kwargs: object
    ) -> subprocess.Popen[bytes]:
        if command[:1] == ["git"]:
            command = [sys.executable, str(stub), *command[1:]]
        return real_popen(command, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "Popen", popen_with_stub)

    started = time.monotonic()
    with pytest.raises(ConfigError, match=r"timed out after 0\.2s"):
        fetch.run_git("clone", "https://example.invalid/repo.git", timeout=0.2)
    elapsed = time.monotonic() - started

    assert elapsed < 3.0
