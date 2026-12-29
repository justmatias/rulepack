from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from rulepack.core.errors import LintError
from rulepack.core.models.lint import (
    EmptySelection,
    ExplicitFiles,
    ScanSelection,
    list_selected_files,
)
from rulepack.core.ports import WorkspaceVcs
from rulepack.lint import select_scan
from rulepack.lint.selection.files import ExclusionPattern
from tests.helpers import PROJECT_STORE, list_relative_names


@pytest.mark.usefixtures("_change_nested_project")
def test_each_mode_selects_only_its_files_when_the_project_is_nested(
    *,
    nested_project: Path,
    scan_selection_case: tuple[dict[str, Any], type[ScanSelection], list[str]],
    workspace_vcs: WorkspaceVcs,
) -> None:
    arguments, kind, expected = scan_selection_case
    config = PROJECT_STORE.resolve_config(start=nested_project)

    selection = select_scan(
        config=config, vcs=workspace_vcs, projects=PROJECT_STORE, **arguments
    )

    assert isinstance(selection, kind)
    files = list_selected_files(selection)
    assert list_relative_names(files, nested_project) == expected


@pytest.mark.usefixtures("_leave_no_changed_file_to_scan")
def test_changed_selection_is_empty_when_no_changed_file_is_left_to_scan(
    nested_project: Path, workspace_vcs: WorkspaceVcs
) -> None:
    config = PROJECT_STORE.resolve_config(start=nested_project)

    selection = select_scan(
        config=config,
        vcs=workspace_vcs,
        projects=PROJECT_STORE,
        changed=True,
        base_ref="HEAD",
    )

    assert selection == EmptySelection()


def test_explicit_selection_works_when_the_project_has_no_git(
    project_without_git: Path, workspace_vcs: WorkspaceVcs
) -> None:
    config = PROJECT_STORE.resolve_config(start=project_without_git)
    assert config.git_root is None

    selection = select_scan(
        config=config,
        vcs=workspace_vcs,
        projects=PROJECT_STORE,
        files=[project_without_git / "a.py"],
    )

    assert selection == ExplicitFiles(files=[(project_without_git / "a.py").resolve()])


def test_changed_selection_fails_when_the_project_has_no_git(
    project_without_git: Path, workspace_vcs: WorkspaceVcs
) -> None:
    config = PROJECT_STORE.resolve_config(start=project_without_git)

    with pytest.raises(LintError, match="needs a git repository"):
        select_scan(
            config=config, vcs=workspace_vcs, projects=PROJECT_STORE, changed=True
        )


def test_exclusion_strips_trailing_spaces_when_preceded_by_an_even_backslash_run() -> (
    None
):
    even = ExclusionPattern.parse(r"vendor\\ ")
    odd = ExclusionPattern.parse(r"vendor\\\ ")

    assert even == ExclusionPattern(pattern=r"**/vendor\\", directories_only=False)
    assert odd == ExclusionPattern(pattern=r"**/vendor\\\ ", directories_only=False)
    assert even is not None
    assert odd is not None
    assert even.hides(PurePosixPath("vendor\\/a.py"))
    assert not even.hides(PurePosixPath("vendor\\ /a.py"))
    assert odd.hides(PurePosixPath("vendor\\ /a.py"))
    assert not odd.hides(PurePosixPath("vendor\\/a.py"))
