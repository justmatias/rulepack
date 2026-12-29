import contextlib
import os
import re
import signal
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.vcs import GitSourceAdapter
from rulepack.core.errors import ConfigError
from rulepack.core.ports import SourceVcs
from rulepack.core.shared import apply_deadline
from tests.helpers.integration import read_head_commit, run_git

from .helpers import StalledGitScripts


@pytest.mark.usefixtures("_publish_another_clone_first")
def test_fetch_clone_keeps_the_other_clone_when_a_parallel_run_finished_first(
    source_url: str, source_work: Path
) -> None:
    clone = GitSourceAdapter.fetch_clone(source_url)

    assert read_head_commit(clone) == read_head_commit(source_work)
    assert (clone / "winner-marker").is_file()
    assert list(clone.parent.iterdir()) == [clone]


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_fetch_clone_leaves_nothing_behind_when_the_rename_fails(
    source_url: str, cache_directory: Path
) -> None:
    with pytest.raises(PermissionError, match="rename denied"):
        GitSourceAdapter.fetch_clone(source_url)

    assert not list(cache_directory.glob("*/*"))


@pytest.mark.usefixtures("_change_to_source_parent")
def test_clone_succeeds_when_the_repository_path_starts_with_a_dash(
    fresh_repository: Path, cache_directory: Path
) -> None:
    source = fresh_repository.rename(fresh_repository.with_name("--source"))
    assert not cache_directory.exists()

    clone = GitSourceAdapter.fetch_clone(source.name)

    assert read_head_commit(clone) == read_head_commit(source)


def test_read_commit_id_resolves_the_commit_when_the_ref_starts_with_a_dash(
    fresh_repository: Path,
) -> None:
    run_git(fresh_repository, "update-ref", "refs/heads/--topic", "HEAD")

    assert GitSourceAdapter.read_commit_id(
        fresh_repository, "--topic"
    ) == read_head_commit(fresh_repository)


@pytest.mark.usefixtures("_export_git_dir")
def test_fetch_clone_leaves_the_hook_repository_alone_when_git_dir_is_set(
    source_url: str, hook_repository: Path
) -> None:
    refs = run_git(hook_repository, "for-each-ref")
    config = run_git(hook_repository, "config", "--local", "--list")
    assert "refs/heads/local-only" in refs

    GitSourceAdapter.fetch_clone(source_url)
    GitSourceAdapter.fetch_clone(source_url)

    assert run_git(hook_repository, "for-each-ref") == refs
    assert run_git(hook_repository, "config", "--local", "--list") == config


@pytest.mark.usefixtures("_rewrite_alias_to_source")
def test_fetch_clone_keeps_git_config_variables_when_cloning(
    aliased_source_url: str, source_work: Path
) -> None:
    clone = GitSourceAdapter.fetch_clone(aliased_source_url)

    assert read_head_commit(clone) == read_head_commit(source_work)


def test_fetch_clone_times_out_when_clone_stalls(
    *,
    source_url: str,
    cache_directory: Path,
    install_stalled_git: Callable[[], list[float]],
) -> None:
    assert not list(cache_directory.glob("*/*"))
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        GitSourceAdapter.fetch_clone(source_url)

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
        GitSourceAdapter.fetch_clone(source_url)

    assert timeouts[0] == pytest.approx(0.01)


def test_fetch_clone_times_out_when_fetch_stalls(
    source_url: str, install_stalled_git: Callable[[], list[float]]
) -> None:
    clone = GitSourceAdapter.fetch_clone(source_url)
    assert clone.is_dir()
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        GitSourceAdapter.fetch_clone(source_url)

    message = str(error_info.value)
    assert message.startswith("git fetch ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)


def test_fetch_clone_names_the_source_when_fetch_exits_with_an_error(
    source_url: str, source_work: Path
) -> None:
    clone = GitSourceAdapter.fetch_clone(source_url)
    assert clone.is_dir()
    bare = source_work.with_suffix(".git")
    bare.rename(bare.with_name("moved.git"))

    with pytest.raises(
        ConfigError, match=rf"^git fetch .+ failed for {re.escape(source_url)}: "
    ):
        GitSourceAdapter.fetch_clone(source_url)

    assert clone.is_dir()


def test_fetch_commit_times_out_when_archive_stalls(
    *,
    source_url: str,
    source_work: Path,
    install_stalled_git: Callable[[], list[float]],
    source_vcs: SourceVcs,
) -> None:
    GitSourceAdapter.fetch_clone(source_url)
    commit = read_head_commit(source_work)
    commit_directory = GitSourceAdapter.locate_cache_directory(source_url) / commit
    assert not commit_directory.exists()
    timeouts = install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        source_vcs.fetch_commit(source_url, commit)

    message = str(error_info.value)
    assert message.startswith("git archive ")
    assert f"failed for {source_url}:" in message
    assert timeouts[0] == pytest.approx(0.05)
    assert not commit_directory.exists()


def test_fetch_commit_fails_and_caches_nothing_when_a_symlink_escapes(
    *, source_url: str, escaping_symlink_commit: str, source_vcs: SourceVcs
) -> None:
    source_cache = GitSourceAdapter.locate_cache_directory(source_url)
    assert not source_cache.exists()

    with pytest.raises(ConfigError) as error_info:
        source_vcs.fetch_commit(source_url, escaping_symlink_commit)

    message = str(error_info.value)
    assert source_url in message
    assert escaping_symlink_commit in message
    assert [path.name for path in source_cache.iterdir()] == ["clone.git"]


@pytest.mark.usefixtures("_fail_process_launch")
def test_packs_fetch_names_source_when_git_launch_fails() -> None:
    with pytest.raises(ConfigError, match=r"failed to run git ls-remote .* for demo"):
        GitSourceAdapter.run_git(
            "ls-remote", "https://example.invalid/repo.git", source="demo"
        )


@pytest.mark.usefixtures("_run_git_through_stalled_stub")
def test_run_git_timeout_interrupts_stub_when_child_holds_output_handles(
    stalled_git_scripts: StalledGitScripts,
) -> None:
    child_ready = stalled_git_scripts.child_ready

    try:
        with pytest.raises(
            ConfigError,
            match=r"git clone https://example\.invalid/repo\.git failed: "
            r"timed out after 0\.05s",
        ):
            GitSourceAdapter.run_git(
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
    assert not stalled_git_scripts.stub_finished.exists()


@pytest.mark.usefixtures("_fail_git_naming_the_url")
def test_fetch_clone_hides_credentials_when_git_exits_with_an_error(
    credential_url: str,
) -> None:
    with pytest.raises(ConfigError, match="unable to access") as error_info:
        GitSourceAdapter.fetch_clone(credential_url)

    assert "TOKEN" not in str(error_info.value)


def test_fetch_clone_hides_credentials_when_git_times_out(
    credential_url: str, install_stalled_git: Callable[[], list[float]]
) -> None:
    install_stalled_git()

    with pytest.raises(ConfigError, match="timed out") as error_info:
        GitSourceAdapter.fetch_clone(credential_url)

    assert "TOKEN" not in str(error_info.value)


@pytest.mark.usefixtures("_fail_process_launch")
def test_run_git_hides_credentials_when_git_launch_fails(credential_url: str) -> None:
    with pytest.raises(ConfigError, match="failed to run git") as error_info:
        GitSourceAdapter.run_git("ls-remote", credential_url, source=credential_url)

    assert "TOKEN" not in str(error_info.value)


@pytest.mark.usefixtures("_clone_for_credential_url")
def test_fetch_commit_hides_credentials_when_extraction_fails(
    *, credential_url: str, escaping_symlink_commit: str, source_vcs: SourceVcs
) -> None:
    with pytest.raises(ConfigError, match="cannot extract") as error_info:
        source_vcs.fetch_commit(credential_url, escaping_symlink_commit)

    assert "TOKEN" not in str(error_info.value)


def test_read_refs_refreshes_the_source_once_when_the_adapter_is_reused(
    *, source_url: str, source_work: Path, source_vcs: SourceVcs
) -> None:
    adapter = source_vcs
    before = adapter.read_refs(source_url)
    run_git(source_work, "push", "--quiet", "origin", "HEAD:refs/heads/later")

    assert adapter.read_refs(source_url) == before
    assert "later" not in before.branches
    assert "later" in GitSourceAdapter().read_refs(source_url).branches
