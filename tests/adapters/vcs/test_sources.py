import contextlib
import os
import re
import signal
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from rulepack.adapters.vcs import GitSourceVcs
from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource
from rulepack.core.ports import SourceVcs
from rulepack.core.shared import apply_deadline
from tests.helpers.integration import read_head_commit, run_git

from .helpers import StalledGitScripts


@pytest.mark.usefixtures("_publish_another_clone_first")
def test_read_refs_keeps_the_other_clone_when_a_parallel_run_finished_first(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    source_vcs: SourceVcs,
) -> None:
    assert not cache_directory.exists()

    source_vcs.read_refs(source_url)

    [clone] = cache_directory.glob("*/clone.git")
    assert read_head_commit(clone) == read_head_commit(source_work)
    assert (clone / "winner-marker").is_file()
    assert {path.name for path in clone.parent.iterdir()} == {
        clone.name,
        GitSourceVcs.LOCK_NAME,
    }


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_read_refs_leaves_nothing_behind_when_the_rename_fails(
    *, source_url: str, cache_directory: Path, source_vcs: SourceVcs
) -> None:
    assert not cache_directory.exists()

    with pytest.raises(PermissionError, match="rename denied"):
        source_vcs.read_refs(source_url)

    assert cache_directory.is_dir()
    assert [path.name for path in cache_directory.glob("*/*")] == [
        GitSourceVcs.LOCK_NAME
    ]


@pytest.mark.usefixtures("_change_to_source_parent")
def test_read_refs_clones_when_the_repository_path_starts_with_a_dash(
    *, fresh_repository: Path, cache_directory: Path, source_vcs: SourceVcs
) -> None:
    source = fresh_repository.rename(fresh_repository.with_name("--source"))
    assert not cache_directory.exists()

    source_vcs.read_refs(source.name)

    [clone] = cache_directory.glob("*/clone.git")
    assert read_head_commit(clone) == read_head_commit(source)


def test_fetch_commit_rejects_a_ref_name_when_it_starts_with_a_dash(
    fresh_repository: Path, source_vcs: SourceVcs
) -> None:
    run_git(fresh_repository, "update-ref", "refs/heads/--topic", "HEAD")

    # Git resolves the branch; the adapter then rejects it for not being its own ID.
    with pytest.raises(ConfigError, match="--topic does not name its own commit"):
        source_vcs.fetch_commit(fresh_repository.as_uri(), "--topic")


@pytest.mark.usefixtures("_export_git_dir")
def test_read_refs_leaves_the_hook_repository_alone_when_git_dir_is_set(
    *, source_url: str, hook_repository: Path, source_vcs: SourceVcs
) -> None:
    refs = run_git(hook_repository, "for-each-ref")
    config = run_git(hook_repository, "config", "--local", "--list")
    assert "refs/heads/local-only" in refs

    source_vcs.read_refs(source_url)  # clones
    GitSourceVcs().read_refs(source_url)  # fetches

    assert run_git(hook_repository, "for-each-ref") == refs
    assert run_git(hook_repository, "config", "--local", "--list") == config


@pytest.mark.usefixtures("_rewrite_alias_to_source")
def test_pin_keeps_git_config_variables_when_cloning(
    *, aliased_source_url: str, source_work: Path, source_vcs: SourceVcs
) -> None:
    entry = source_vcs.pin(GitSource(git=aliased_source_url, ref="main"))

    assert entry.commit == read_head_commit(source_work)


def test_read_refs_times_out_when_clone_stalls(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
    source_vcs: SourceVcs,
) -> None:
    assert not list(cache_directory.glob("*/*"))
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        source_vcs.read_refs(source_url)

    message = str(error_info.value)
    assert message.startswith("failed to run git clone ")
    assert f" for {source_url}: timed out" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert [path.name for path in cache_directory.glob("*/*")] == [
        GitSourceVcs.LOCK_NAME
    ]


def test_read_refs_times_out_at_the_deadline_when_it_comes_before_the_git_timeout(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
    frozen_clock: Callable[[], float],
    source_vcs: SourceVcs,
) -> None:
    assert not list(cache_directory.glob("*/*"))
    timeouts = install_stalled_git()

    with (
        apply_deadline(100.01, clock=frozen_clock),
        pytest.raises(ConfigError, match="timed out"),
    ):
        source_vcs.read_refs(source_url)

    assert timeouts[0] == pytest.approx(0.01)
    assert [path.name for path in cache_directory.glob("*/*")] == [
        GitSourceVcs.LOCK_NAME
    ]


def test_read_refs_times_out_when_fetch_stalls(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
    source_vcs: SourceVcs,
) -> None:
    source_vcs.read_refs(source_url)
    assert list(cache_directory.glob("*/clone.git"))
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        GitSourceVcs().read_refs(source_url)

    message = str(error_info.value)
    assert message.startswith("failed to run git fetch ")
    assert f" for {source_url}: timed out" in message
    assert timeouts[0] == pytest.approx(0.05)


def test_read_refs_names_the_source_when_fetch_exits_with_an_error(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    source_vcs: SourceVcs,
) -> None:
    source_vcs.read_refs(source_url)
    [clone] = cache_directory.glob("*/clone.git")
    bare = source_work.with_suffix(".git")
    bare.rename(bare.with_name("moved.git"))

    with pytest.raises(
        ConfigError, match=rf"^git fetch .+ failed for {re.escape(source_url)}: "
    ):
        GitSourceVcs().read_refs(source_url)

    assert clone.is_dir()


def test_fetch_commit_times_out_when_archive_stalls(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
    source_vcs: SourceVcs,
) -> None:
    source_vcs.read_refs(source_url)
    commit = read_head_commit(source_work)
    [clone] = cache_directory.glob("*/clone.git")
    commit_directory = clone.parent / commit
    assert not commit_directory.exists()
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        source_vcs.fetch_commit(source_url, commit)

    message = str(error_info.value)
    assert message.startswith("failed to run git archive ")
    assert f" for {source_url}: timed out" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert not commit_directory.exists()


def test_fetch_commit_fails_and_caches_nothing_when_a_symlink_escapes(
    *,
    source_url: str,
    escaping_symlink_commit: str,
    cache_directory: Path,
    source_vcs: SourceVcs,
) -> None:
    assert not cache_directory.exists()

    with pytest.raises(ConfigError) as error_info:
        source_vcs.fetch_commit(source_url, escaping_symlink_commit)

    message = str(error_info.value)
    assert source_url in message
    assert escaping_symlink_commit in message
    [source_cache] = cache_directory.iterdir()
    assert sorted(path.name for path in source_cache.iterdir()) == sorted([
        "clone.git",
        GitSourceVcs.LOCK_NAME,
    ])


@pytest.mark.usefixtures("_hide_git")
def test_read_refs_names_the_source_when_git_launch_fails(
    source_vcs: SourceVcs,
) -> None:
    url = "https://example.invalid/repo.git"

    with pytest.raises(
        ConfigError, match=rf"failed to run git clone .* for {re.escape(url)}"
    ):
        source_vcs.read_refs(url)


@pytest.mark.usefixtures("_run_git_through_stalled_stub", "_shorten_git_timeout")
def test_read_refs_timeout_interrupts_stub_when_child_holds_output_handles(
    stalled_git_scripts: StalledGitScripts, source_vcs: SourceVcs
) -> None:
    child_ready = stalled_git_scripts.child_ready

    try:
        with pytest.raises(
            ConfigError,
            match=r"git clone .* https://example\.invalid/repo\.git .*"
            r"timed out after 0\.05s",
        ):
            source_vcs.read_refs("https://example.invalid/repo.git")
    finally:
        if child_ready.is_file():
            pid_text = child_ready.read_text(encoding="utf-8").strip()
            if pid_text:
                with contextlib.suppress(OSError):
                    os.kill(int(pid_text), signal.SIGTERM)

    assert child_ready.is_file()
    assert not stalled_git_scripts.stub_finished.exists()


@pytest.mark.usefixtures("_fail_git_naming_the_url")
def test_read_refs_hides_credentials_when_git_exits_with_an_error(
    credential_url: str, source_vcs: SourceVcs
) -> None:
    with pytest.raises(ConfigError, match="unable to access") as error_info:
        source_vcs.read_refs(credential_url)

    assert "TOKEN" not in str(error_info.value)


def test_read_refs_hides_credentials_when_git_times_out(
    *,
    credential_url: str,
    install_stalled_git: Callable[[], list[float]],
    source_vcs: SourceVcs,
) -> None:
    install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        source_vcs.read_refs(credential_url)

    assert "TOKEN" not in str(error_info.value)


@pytest.mark.usefixtures("_hide_git")
def test_read_refs_hides_credentials_when_git_launch_fails(
    credential_url: str, source_vcs: SourceVcs
) -> None:
    with pytest.raises(ConfigError, match="failed to run git") as error_info:
        source_vcs.read_refs(credential_url)

    assert "TOKEN" not in str(error_info.value)


@pytest.mark.usefixtures("_rewrite_credential_url_to_source")
def test_fetch_commit_hides_credentials_when_extraction_fails(
    *, credential_url: str, escaping_symlink_commit: str, source_vcs: SourceVcs
) -> None:
    with pytest.raises(ConfigError, match="cannot extract") as error_info:
        source_vcs.fetch_commit(credential_url, escaping_symlink_commit)

    assert "TOKEN" not in str(error_info.value)


def test_read_refs_uses_the_cached_clone_when_the_vcs_is_reused(
    *, source_url: str, source_work: Path, source_vcs: SourceVcs
) -> None:
    before = source_vcs.read_refs(source_url)
    run_git(source_work, "push", "--quiet", "origin", "HEAD:refs/heads/later")

    assert source_vcs.read_refs(source_url) == before
    assert "later" not in before.branches
    assert "later" in GitSourceVcs().read_refs(source_url).branches


def test_read_refs_times_out_when_another_connection_holds_the_fetch_lock(
    *,
    source_url: str,
    fetch_lock_holder: sqlite3.Connection,
    shorten_git_timeout: Callable[[], None],
) -> None:
    assert fetch_lock_holder.in_transaction
    shorten_git_timeout()

    with pytest.raises(
        ConfigError,
        match=r"timed out waiting for the fetch lock .*database is locked",
    ) as error_info:
        GitSourceVcs().read_refs(source_url)

    assert source_url in str(error_info.value)


def test_read_refs_times_out_at_the_deadline_when_waiting_for_the_fetch_lock(
    *,
    source_url: str,
    fetch_lock_holder: sqlite3.Connection,
    frozen_clock: Callable[[], float],
) -> None:
    assert fetch_lock_holder.in_transaction

    with (
        apply_deadline(frozen_clock(), clock=frozen_clock),
        pytest.raises(
            ConfigError,
            match=r"timed out waiting for the fetch lock .*database is locked",
        ),
    ):
        GitSourceVcs().read_refs(source_url)


def test_read_refs_waits_for_the_fetch_lock_when_it_is_released(
    *,
    source_url: str,
    fetch_lock_holder: sqlite3.Connection,
    lock_attempt_event: threading.Event,
) -> None:
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(GitSourceVcs().read_refs, source_url)
        assert lock_attempt_event.wait(timeout=10)
        assert not future.done()
        fetch_lock_holder.rollback()
        refs = future.result(timeout=30)

    assert "main" in refs.branches


def test_read_refs_succeeds_when_several_runs_fetch_the_same_clone(
    *, source_url: str, source_work: Path, source_vcs: SourceVcs
) -> None:
    source_vcs.read_refs(source_url)
    run_git(source_work, "push", "--quiet", "origin", "HEAD:refs/heads/parallel")

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(
            executor.map(lambda _: GitSourceVcs().read_refs(source_url), range(4))
        )

    assert all("parallel" in refs.branches for refs in results)


def test_read_refs_releases_the_fetch_lock_when_fetch_fails(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    source_vcs: SourceVcs,
) -> None:
    source_vcs.read_refs(source_url)
    [clone] = cache_directory.glob("*/clone.git")
    bare = source_work.with_suffix(".git")
    bare.rename(bare.with_name("moved.git"))

    with pytest.raises(ConfigError, match="git fetch"):
        GitSourceVcs().read_refs(source_url)

    with contextlib.closing(
        sqlite3.connect(clone.parent / GitSourceVcs.LOCK_NAME, timeout=0)
    ) as lock:
        lock.execute("BEGIN IMMEDIATE")


@pytest.mark.usefixtures("_trace_git")
# pylint: disable-next=too-many-arguments  # fixtures for a concurrent fetch race
def test_fetch_commit_skips_fetch_when_another_run_fetched_while_it_waited(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    fetch_lock_holder: sqlite3.Connection,
    lock_attempt_event: threading.Event,
    git_trace: Path,
) -> None:
    run_git(source_work, "commit", "--allow-empty", "--quiet", "-m", "later")
    commit = read_head_commit(source_work)
    run_git(source_work, "push", "--quiet", "origin", "main")
    [clone] = cache_directory.glob("*/clone.git")

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(GitSourceVcs().fetch_commit, source_url, commit)
        assert lock_attempt_event.wait(timeout=10)
        run_git(
            clone,
            "fetch",
            "--quiet",
            "origin",
            "+refs/heads/*:refs/heads/*",
            "+refs/tags/*:refs/tags/*",
        )
        assert not future.done()
        fetch_lock_holder.rollback()
        result = future.result(timeout=30)

    assert result == clone.parent / commit
    assert (result / "packs.toml").is_file()
    trace = git_trace.read_text(encoding="utf-8")
    assert "archive" in trace
    assert "--prune" not in trace


def test_fetch_commit_reuses_extracted_commit_when_extracted_while_it_waited(
    *,
    source_url: str,
    source_work: Path,
    cache_directory: Path,
    fetch_lock_holder: sqlite3.Connection,
    lock_attempt_event: threading.Event,
) -> None:
    run_git(source_work, "commit", "--allow-empty", "--quiet", "-m", "later")
    commit = read_head_commit(source_work)
    run_git(source_work, "push", "--quiet", "origin", "main")
    [clone] = cache_directory.glob("*/clone.git")
    final = clone.parent / commit
    bare = source_work.with_suffix(".git")

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(GitSourceVcs().fetch_commit, source_url, commit)
        assert lock_attempt_event.wait(timeout=10)
        final.mkdir()
        (final / "winner-marker").write_text("done", encoding="utf-8")
        bare.rename(bare.with_name("moved.git"))
        assert not future.done()
        fetch_lock_holder.rollback()
        result = future.result(timeout=30)

    assert result == final
    assert (final / "winner-marker").is_file()
