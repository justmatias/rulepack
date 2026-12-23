import contextlib
import os
import shutil
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import pytest

from rulepack.config import ConfigError
from rulepack.packs.sources import fetch
from rulepack.utils import apply_deadline
from rulepack.utils.settings import RuntimeSettings
from tests.helpers import read_head_commit, run_git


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
    install_stalled_git: Callable[[], list[float]],
) -> None:
    assert not list(cache_directory.glob("*/*"))
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        fetch.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git clone ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert not list(cache_directory.glob("*/*"))


def test_fetch_clone_times_out_at_the_deadline_when_it_comes_before_the_git_timeout(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
    frozen_clock: Callable[[], float],
) -> None:
    assert not list(cache_directory.glob("*/*"))
    timeouts = install_stalled_git()

    with (
        apply_deadline(100.01, clock=frozen_clock),
        pytest.raises(ConfigError, match="timed out"),
    ):
        fetch.fetch_clone(source_url)

    assert timeouts[0] == pytest.approx(0.01)


def test_fetch_clone_times_out_when_fetch_stalls(
    source_url: str, install_stalled_git: Callable[[], list[float]]
) -> None:
    clone = fetch.fetch_clone(source_url)
    assert clone.is_dir()
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        fetch.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git fetch ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)


def test_fetch_clone_names_the_source_when_fetch_exits_with_an_error(
    source_url: str, source_work: Path
) -> None:
    clone = fetch.fetch_clone(source_url)
    assert clone.is_dir()
    bare = source_work.with_suffix(".git")
    bare.rename(bare.with_name("moved.git"))

    with pytest.raises(ConfigError, match="does not") as error_info:
        fetch.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git fetch ")
    assert f"failed for {source_url}:" in message
    assert clone.is_dir()


def test_fetch_commit_times_out_when_archive_stalls(
    *,
    source_url: str,
    source_work: Path,
    install_stalled_git: Callable[[], list[float]],
) -> None:
    fetch.fetch_clone(source_url)
    commit = read_head_commit(source_work)
    commit_directory = fetch.locate_cache_directory(source_url) / commit
    assert not commit_directory.exists()
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        fetch.fetch_commit(source_url, commit)

    message = str(error_info.value)
    assert message.startswith("git archive ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert not commit_directory.exists()


def test_packs_lock_fails_with_timeout_error_when_git_stalls(
    *,
    consumer: Path,
    lock_file: Path,
    source_url: str,
    install_stalled_git: Callable[[], list[float]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert not lock_file.exists()
    timeouts = install_stalled_git()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 2
    assert "git clone" in completed.stderr
    assert source_url in completed.stderr
    assert "timed out" in completed.stderr
    assert timeouts[0] == pytest.approx(0.05)
    assert not lock_file.exists()


@pytest.mark.usefixtures("_set_git_timeout")
def test_runtime_settings_reads_git_timeout_when_env_is_set() -> None:
    assert pytest.approx(12.5) == RuntimeSettings().RULEPACK_GIT_TIMEOUT


def test_run_git_timeout_interrupts_stub_when_child_holds_output_handles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    child_ready = tmp_path / "child-ready.txt"
    stub_finished = tmp_path / "stub-finished.txt"
    child_script = tmp_path / "holding_child.py"
    child_script.write_text(
        "import os, pathlib, sys, threading\n"
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8')\n"
        "threading.Event().wait(30)\n",
        encoding="utf-8",
    )
    stub = tmp_path / "git_with_child.py"
    stub.write_text(
        "import pathlib, subprocess, sys, threading\n"
        f"subprocess.Popen([sys.executable, {str(child_script)!r}, "
        f"{str(child_ready)!r}])\n"
        "threading.Event().wait(30)\n"
        f"pathlib.Path({str(stub_finished)!r}).write_text('done', encoding='utf-8')\n",
        encoding="utf-8",
    )
    real_popen = subprocess.Popen

    @contextlib.contextmanager
    def popen_with_stub(
        command: list[str], **kwargs: Any
    ) -> Generator[subprocess.Popen[bytes], None, None]:
        with real_popen([sys.executable, str(stub), *command[1:]], **kwargs) as process:
            waiter = threading.Event()
            for _ in range(200):
                if child_ready.is_file() and child_ready.read_text(encoding="utf-8"):
                    break
                waiter.wait(0.05)
            yield process

    monkeypatch.setattr(subprocess, "Popen", popen_with_stub)

    try:
        with pytest.raises(
            ConfigError,
            match=r"git clone https://example\.invalid/repo\.git failed: "
            r"timed out after 0\.05s",
        ):
            fetch.run_git(
                "clone",
                "https://example.invalid/repo.git",
                timeout=0.05,
            )
    finally:
        if child_ready.is_file():
            pid_text = child_ready.read_text(encoding="utf-8").strip()
            if pid_text:
                with contextlib.suppress(OSError):
                    os.kill(int(pid_text), signal.SIGTERM)

    assert child_ready.is_file()
    assert not stub_finished.exists()
