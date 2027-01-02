from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.errors import LintError
from rulepack.core.models.lint import ChangedSelection, EmptySelection
from rulepack.core.ports import WorkspaceVcs
from rulepack.core.shared import apply_deadline
from tests.helpers.integration import point_origin_head_at, run_git, symlink_or_skip
from tests.helpers.pure import list_relative_names


def test_lists_committed_uncommitted_and_untracked_files_when_each_kind_exists(
    *,
    feature_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> None:
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)
    (feature_repository / "b.py").write_text("x = 3\n", encoding="utf-8")
    (feature_repository / "new.py").write_text("y = 1\n", encoding="utf-8")

    changed = workspace_vcs.list_changed_files(root=feature_repository)

    assert isinstance(changed, ChangedSelection)
    assert list_relative_names(changed.files, feature_repository) == [
        "a.py",
        "b.py",
        "new.py",
    ]


def test_leaves_out_files_when_they_were_deleted(
    *,
    feature_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> None:
    (feature_repository / "b.py").unlink()
    commit(feature_repository)

    assert workspace_vcs.list_changed_files(root=feature_repository) == EmptySelection()


def test_lists_new_name_when_file_was_renamed(
    *,
    feature_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> None:
    run_git(feature_repository, "mv", "a.py", "renamed.py")
    commit(feature_repository)

    changed = workspace_vcs.list_changed_files(root=feature_repository)

    assert isinstance(changed, ChangedSelection)
    assert list_relative_names(changed.files, feature_repository) == ["renamed.py"]


def test_fails_when_explicit_base_ref_is_missing(
    feature_repository: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError, match="does not exist"):
        workspace_vcs.list_changed_files(
            root=feature_repository, base_ref="origin/missing"
        )


@pytest.mark.parametrize("path_selection", ["untracked", "changed"])
def test_lists_non_ascii_paths_when_git_quotes_paths(
    *, feature_repository: Path, path_selection: str, workspace_vcs: WorkspaceVcs
) -> None:
    path = feature_repository / "café.py"
    path.write_text("x = 2\n", encoding="utf-8")
    run_git(feature_repository, "config", "core.quotePath", "true")
    if path_selection == "changed":
        run_git(feature_repository, "add", "--", path.name)

    changed = workspace_vcs.list_changed_files(root=feature_repository)

    assert isinstance(changed, ChangedSelection)
    assert changed.files == [path]


def test_fails_when_the_folder_is_not_a_git_repository(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError, match=r"git diff .* failed"):
        workspace_vcs.list_changed_files(root=tmp_path)


@pytest.mark.usefixtures("_commit_unrelated_history")
@pytest.mark.parametrize("base_ref", [None, "main"], ids=["default", "explicit"])
def test_fails_when_the_base_ref_has_no_merge_base(
    *, feature_repository: Path, workspace_vcs: WorkspaceVcs, base_ref: str | None
) -> None:
    with pytest.raises(LintError, match="no merge base between 'main'"):
        workspace_vcs.list_changed_files(root=feature_repository, base_ref=base_ref)


@pytest.mark.parametrize("default_ref", ["heads/master", "remotes/origin/master"])
def test_lists_committed_changes_when_the_default_branch_is_master(
    *,
    feature_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
    default_ref: str,
) -> None:
    run_git(feature_repository, "update-ref", f"refs/{default_ref}", "main")
    run_git(feature_repository, "branch", "--quiet", "-D", "main")
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)

    changed = workspace_vcs.list_changed_files(root=feature_repository)

    assert isinstance(changed, ChangedSelection)
    assert list_relative_names(changed.files, feature_repository) == ["a.py"]


def test_fails_when_no_default_base_ref_exists(
    feature_repository: Path, workspace_vcs: WorkspaceVcs
) -> None:
    run_git(feature_repository, "branch", "--quiet", "-D", "main")

    with pytest.raises(LintError, match=r"none of origin/HEAD, .* exists"):
        workspace_vcs.list_changed_files(root=feature_repository)


def test_lists_committed_changes_when_the_explicit_base_starts_with_a_dash(
    *,
    feature_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> None:
    run_git(feature_repository, "update-ref", "refs/heads/--base", "HEAD")
    path = feature_repository / "a.py"
    path.write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)

    changed = workspace_vcs.list_changed_files(
        root=feature_repository, base_ref="--base"
    )

    assert isinstance(changed, ChangedSelection)
    assert changed.files == [path]


@pytest.mark.usefixtures("_branch_from_origin_develop")
def test_compares_against_the_remote_default_branch_when_origin_head_is_set(
    feature_repository: Path, workspace_vcs: WorkspaceVcs
) -> None:
    before = workspace_vcs.list_changed_files(root=feature_repository)
    point_origin_head_at(feature_repository, "develop")

    after = workspace_vcs.list_changed_files(root=feature_repository)

    assert isinstance(before, ChangedSelection)
    assert isinstance(after, ChangedSelection)
    assert list_relative_names(before.files, feature_repository) == ["a.py", "b.py"]
    assert list_relative_names(after.files, feature_repository) == ["a.py"]


def test_changed_files_times_out_when_deadline_has_expired(
    feature_repository: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with (
        apply_deadline(0, clock=lambda: 1),
        pytest.raises(LintError, match="timed out before it started"),
    ):
        workspace_vcs.list_changed_files(root=feature_repository)


def test_lists_an_untracked_file_named_head_when_the_base_is_head(
    feature_repository: Path, workspace_vcs: WorkspaceVcs
) -> None:
    (feature_repository / "HEAD").touch()
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")

    changed = workspace_vcs.list_changed_files(root=feature_repository, base_ref="HEAD")

    assert isinstance(changed, ChangedSelection)
    assert changed.files == sorted((
        feature_repository / "HEAD",
        feature_repository / "a.py",
    ))


def test_lists_each_uncommitted_file_when_the_root_is_in_a_subfolder(
    nested_project: Path, workspace_vcs: WorkspaceVcs
) -> None:
    changed = workspace_vcs.list_changed_files(root=nested_project, base_ref="HEAD")

    assert isinstance(changed, ChangedSelection)
    assert list_relative_names(changed.files, nested_project) == [
        "edited.py",
        "renamed.py",
        "staged.py",
        "untracked.py",
    ]


def test_lists_staged_and_untracked_files_when_there_is_no_commit(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    run_git(tmp_path, "init", "--quiet")
    for name in ("staged.py", "untracked.py"):
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    run_git(tmp_path, "add", "staged.py")

    changed = workspace_vcs.list_changed_files(root=tmp_path, base_ref="HEAD")

    assert isinstance(changed, ChangedSelection)
    assert changed.diff_base is None
    assert list_relative_names(changed.files, tmp_path) == [
        "staged.py",
        "untracked.py",
    ]


def test_lists_a_file_when_a_regular_file_replaces_a_symlink(
    *,
    tracked_symlink: Path,
    list_after_type_change: Callable[[], EmptySelection | ChangedSelection],
) -> None:
    assert run_git(
        tracked_symlink.parent, "ls-files", "-s", "--", tracked_symlink.name
    ).startswith("120000")
    tracked_symlink.write_text("x = 1\n", encoding="utf-8")

    changed = list_after_type_change()

    assert isinstance(changed, ChangedSelection)
    assert changed.files == [tracked_symlink]


def test_lists_nothing_when_a_symlink_replaces_a_regular_file(
    *,
    fresh_repository: Path,
    commit: Callable[..., None],
    list_after_type_change: Callable[[], EmptySelection | ChangedSelection],
) -> None:
    target = fresh_repository / "target.py"
    target.write_text("x = 1", encoding="utf-8")
    (fresh_repository / "other.py").write_text("y = 1", encoding="utf-8")
    commit(fresh_repository)
    assert target.is_file() and not target.is_symlink()

    target.unlink()
    symlink_or_skip(link=target, target="other.py")

    assert list_after_type_change() == EmptySelection()
