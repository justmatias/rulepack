from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import LintError
from rulepack.core.lint import select_scan
from rulepack.core.lint.selection import ExclusionPattern
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    ScanSelection,
    list_selected_files,
)
from rulepack.core.ports import WorkspaceVcs
from rulepack.core.shared import normalize_file_key
from tests.helpers.integration import PROJECT_STORE
from tests.helpers.pure import list_relative_names


@pytest.mark.usefixtures("_change_nested_project")
def test_each_mode_selects_only_its_files_when_the_project_is_nested(
    *,
    nested_project: Path,
    scan_selection_case: tuple[dict[str, Any], type[ScanSelection], list[str]],
    nested_changed_vcs: WorkspaceVcs,
) -> None:
    arguments, kind, expected = scan_selection_case
    config = PROJECT_STORE.resolve_config(start=nested_project)

    selection = select_scan(
        config=config, vcs=nested_changed_vcs, projects=PROJECT_STORE, **arguments
    )

    assert isinstance(selection, kind)
    files = list_selected_files(selection)
    assert list_relative_names(files, nested_project) == expected


@pytest.mark.parametrize(
    "exclude_all", [False, True], ids=["nothing-changed", "all-excluded"]
)
def test_changed_selection_is_empty_when_no_changed_file_is_left_to_scan(
    *,
    nested_project: Path,
    exclude_all: bool,
    empty_vcs: WorkspaceVcs,
) -> None:
    vcs: WorkspaceVcs = empty_vcs
    if exclude_all:
        (nested_project / ".rulepack.toml").write_text(
            '[scan]\nexclude = ["**"]\n', encoding="utf-8"
        )
        vcs = FakeWorkspaceVcs(
            changes=ChangedSelection(
                files=[nested_project / "kept.py"], diff_base="HEAD"
            ),
            changed_lines=ChangedLines(),
        )
    config = PROJECT_STORE.resolve_config(start=nested_project)

    selection = select_scan(
        config=config,
        vcs=vcs,
        projects=PROJECT_STORE,
        changed=True,
        base_ref="HEAD",
    )

    assert selection == EmptySelection()


def test_explicit_selection_works_when_the_project_has_no_git(
    project_without_git: Path, empty_vcs: WorkspaceVcs
) -> None:
    config = PROJECT_STORE.resolve_config(start=project_without_git)
    assert config.git_root is None

    selection = select_scan(
        config=config,
        vcs=empty_vcs,
        projects=PROJECT_STORE,
        files=[project_without_git / "a.py"],
    )

    assert selection == ExplicitFiles(files=[(project_without_git / "a.py").resolve()])


def test_changed_selection_fails_when_the_project_has_no_git(
    project_without_git: Path, empty_vcs: WorkspaceVcs
) -> None:
    config = PROJECT_STORE.resolve_config(start=project_without_git)

    with pytest.raises(LintError, match="needs a git repository"):
        select_scan(config=config, vcs=empty_vcs, projects=PROJECT_STORE, changed=True)


@pytest.mark.usefixtures("_change_nested_project")
@pytest.mark.parametrize(
    ("mode", "expected"),
    [("explicit", ["untracked.py"]), ("changed", ["notes.txt", "untracked.py"])],
    ids=["explicit", "changed"],
)
def test_selected_files_have_relative_keys_when_the_project_root_is_a_symlink(
    *,
    linked_project: Path,
    mode: str,
    expected: list[str],
    nested_changed_vcs: WorkspaceVcs,
) -> None:
    config = PROJECT_STORE.resolve_config(start=linked_project)
    through_link = linked_project / "untracked.py"
    # Keys are lexical, so only a path resolved on the way in is relative.
    assert normalize_file_key(through_link, root=config.root) != "untracked.py"

    selection = select_scan(
        config=config,
        vcs=nested_changed_vcs,
        projects=PROJECT_STORE,
        files=[through_link] if mode == "explicit" else None,
        changed=mode == "changed",
        base_ref="HEAD",
    )

    keys = [
        normalize_file_key(path, root=config.root)
        for path in list_selected_files(selection)
    ]
    assert keys == expected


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
