import shutil
from pathlib import Path

import pytest

from rulepack.packs import fetch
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
