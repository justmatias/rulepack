import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.lint import LintError
from rulepack.lint.selection.git import list_changed_files, list_uncommitted_files
from rulepack.utils import apply_deadline
from tests.helpers import list_relative_names, point_origin_head_at, run_git


def test_lists_committed_uncommitted_and_untracked_files_when_each_kind_exists(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")
    (feature_repository / "new.py").write_text("y = 1\n", encoding="utf-8")

    changed = list_changed_files(root=feature_repository).paths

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

    assert list_changed_files(root=feature_repository).paths == []


def test_lists_new_name_when_file_was_renamed(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    run_git(feature_repository, "mv", "a.py", "renamed.py")
    commit(feature_repository)

    changed = list_changed_files(root=feature_repository).paths

    assert list_relative_names(changed, feature_repository) == ["renamed.py"]


def test_fails_when_explicit_base_ref_is_missing(feature_repository: Path) -> None:
    with pytest.raises(LintError, match="does not exist"):
        list_changed_files(root=feature_repository, base_ref="origin/missing")


def test_lists_non_ascii_paths_when_git_quotes_paths(
    feature_repository: Path, path_selection: str
) -> None:
    path = feature_repository / "café.py"
    path.write_text("x = 2\n", encoding="utf-8")
    run_git(feature_repository, "config", "core.quotePath", "true")
    if path_selection == "changed":
        run_git(feature_repository, "add", "--", path.name)

    assert list_changed_files(root=feature_repository).paths == [path]


def test_fails_when_the_folder_is_not_a_git_repository(tmp_path: Path) -> None:
    with pytest.raises(LintError, match=r"git diff .* failed"):
        list_changed_files(root=tmp_path)


@pytest.mark.usefixtures("_commit_unrelated_history")
def test_fails_when_explicit_base_ref_has_no_merge_base(
    feature_repository: Path,
) -> None:
    with pytest.raises(LintError, match="no merge base between 'main'"):
        list_changed_files(root=feature_repository, base_ref="main")


@pytest.mark.usefixtures("_commit_unrelated_history")
def test_compares_against_head_when_default_base_ref_has_no_merge_base(
    feature_repository: Path,
) -> None:
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")

    changed = list_changed_files(root=feature_repository).paths

    assert list_relative_names(changed, feature_repository) == ["b.py"]


def test_lists_committed_changes_when_the_explicit_base_starts_with_a_dash(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    run_git(feature_repository, "update-ref", "refs/heads/--base", "HEAD")
    path = feature_repository / "a.py"
    path.write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)

    assert list_changed_files(root=feature_repository, base_ref="--base").paths == [
        path
    ]


@pytest.mark.usefixtures("_branch_from_origin_develop")
def test_compares_against_the_remote_default_branch_when_origin_head_is_set(
    feature_repository: Path,
) -> None:
    before = list_changed_files(root=feature_repository).paths
    point_origin_head_at(feature_repository, "develop")

    after = list_changed_files(root=feature_repository).paths

    assert list_relative_names(before, feature_repository) == ["a.py", "b.py"]
    assert list_relative_names(after, feature_repository) == ["a.py"]


def test_changed_files_times_out_when_deadline_has_expired(
    feature_repository: Path,
) -> None:
    with apply_deadline(0, clock=lambda: 1), pytest.raises(subprocess.TimeoutExpired):
        list_changed_files(root=feature_repository)


@pytest.mark.usefixtures("_change_files_with_spaces")
def test_lists_whole_paths_when_uncommitted_files_have_spaces(
    feature_repository: Path,
) -> None:
    changed = list_uncommitted_files(
        root=feature_repository, git_root=feature_repository
    ).paths

    assert list_relative_names(changed, feature_repository) == [
        "new name.py",
        "old notes.py",
        "un tracked.py",
    ]


def test_lists_a_conflicted_file_when_a_merge_is_unfinished(
    feature_repository: Path, conflict_merge: Callable[[], str]
) -> None:
    before = list_uncommitted_files(
        root=feature_repository, git_root=feature_repository
    ).paths
    name = conflict_merge()

    after = list_uncommitted_files(
        root=feature_repository, git_root=feature_repository
    ).paths

    assert before == []
    assert list_relative_names(after, feature_repository) == [name]
