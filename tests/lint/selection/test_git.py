from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.lint.selection import (
    ChangedFilesError,
    list_changed_files,
    read_staged_blobs,
)
from tests import list_relative_names, point_origin_head_at, run_git


def test_lists_committed_uncommitted_and_untracked_files_when_not_staged(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")
    (feature_repository / "new.py").write_text("y = 1\n", encoding="utf-8")

    changed = list_changed_files(root=feature_repository)

    assert list_relative_names(changed, feature_repository) == [
        "a.py",
        "b.py",
        "new.py",
    ]


def test_leaves_out_files_when_they_were_deleted(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    (feature_repository / "b.py").unlink()
    commit(feature_repository)

    assert list_changed_files(root=feature_repository) == []


def test_lists_new_name_when_file_was_renamed(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    run_git(feature_repository, "mv", "a.py", "renamed.py")
    commit(feature_repository)

    changed = list_changed_files(root=feature_repository)

    assert list_relative_names(changed, feature_repository) == ["renamed.py"]


def test_reads_only_staged_files_when_others_are_modified(
    feature_repository: Path,
) -> None:
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")
    run_git(feature_repository, "add", "a.py")

    staged = read_staged_blobs(feature_repository)

    assert list_relative_names(list(staged), feature_repository) == ["a.py"]


def test_fails_when_explicit_base_ref_is_missing(feature_repository: Path) -> None:
    with pytest.raises(ChangedFilesError, match="does not exist"):
        list_changed_files(root=feature_repository, base_ref="origin/missing")


def test_lists_non_ascii_paths_when_git_quotes_paths(
    feature_repository: Path, path_selection: str
) -> None:
    path = feature_repository / "café.py"
    path.write_text("x = 2\n", encoding="utf-8")
    run_git(feature_repository, "config", "core.quotePath", "true")
    if path_selection == "changed":
        run_git(feature_repository, "add", "--", path.name)

    assert list_changed_files(root=feature_repository) == [path]


def test_reads_non_ascii_paths_when_git_quotes_paths(feature_repository: Path) -> None:
    path = feature_repository / "café.py"
    path.write_text("x = 2\n", encoding="utf-8")
    run_git(feature_repository, "config", "core.quotePath", "true")
    run_git(feature_repository, "add", "--", path.name)

    assert list(read_staged_blobs(feature_repository)) == [path]


def test_falls_back_to_local_branch_when_default_base_ref_is_missing(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)

    changed = list_changed_files(root=feature_repository)

    assert list_relative_names(changed, feature_repository) == ["a.py"]


def test_fails_when_the_folder_is_not_a_git_repository(tmp_path: Path) -> None:
    with pytest.raises(ChangedFilesError, match=r"git diff .* failed"):
        read_staged_blobs(tmp_path)


def test_leaves_out_a_staged_entry_when_it_is_a_symlink(
    feature_repository: Path,
) -> None:
    blob = run_git(feature_repository, "rev-parse", "HEAD:a.py").strip()
    run_git(
        feature_repository, "update-index", "--add", "--cacheinfo",
        f"120000,{blob},link.py",
    )  # fmt: skip

    assert not read_staged_blobs(feature_repository)


@pytest.mark.usefixtures("_commit_unrelated_history")
def test_fails_when_explicit_base_ref_has_no_merge_base(
    feature_repository: Path,
) -> None:
    with pytest.raises(ChangedFilesError, match="no merge base between 'main'"):
        list_changed_files(root=feature_repository, base_ref="main")


@pytest.mark.usefixtures("_commit_unrelated_history")
def test_compares_against_head_when_default_base_ref_has_no_merge_base(
    feature_repository: Path,
) -> None:
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")

    changed = list_changed_files(root=feature_repository)

    assert list_relative_names(changed, feature_repository) == ["b.py"]


def test_lists_committed_changes_when_the_explicit_base_starts_with_a_dash(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    run_git(feature_repository, "update-ref", "refs/heads/--base", "HEAD")
    path = feature_repository / "a.py"
    path.write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)

    assert list_changed_files(root=feature_repository, base_ref="--base") == [path]


@pytest.mark.usefixtures("_branch_from_origin_develop")
def test_compares_against_the_remote_default_branch_when_origin_head_is_set(
    feature_repository: Path,
) -> None:
    before = list_changed_files(root=feature_repository)
    point_origin_head_at(feature_repository, "develop")

    after = list_changed_files(root=feature_repository)

    assert list_relative_names(before, feature_repository) == ["a.py", "b.py"]
    assert list_relative_names(after, feature_repository) == ["a.py"]
