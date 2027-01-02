from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.errors import LintError
from rulepack.core.lint import select_changed_files, select_files
from rulepack.core.lint.selection import ExclusionPattern
from rulepack.core.models.config import ProjectConfig, ResolvedConfig, ScanSettings
from rulepack.core.models.lint import (
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    list_selected_files,
)
from rulepack.core.ports import WorkspaceVcs
from tests.helpers.pure import list_relative_names


@pytest.mark.parametrize(
    ("names", "expected"),
    [(["kept.py", "missing.py", "notes.txt"], ["kept.py", "notes.txt"]), ([], [])],
    ids=["one-missing", "none"],
)
def test_explicit_selection_keeps_the_files_that_exist_when_one_is_missing(
    *,
    nested_project: Path,
    nested_projects: FakeProjectStore,
    names: list[str],
    expected: list[str],
) -> None:
    selection = select_files(
        config=nested_projects.resolve_config(start=nested_project),
        paths=[nested_project / name for name in names],
        projects=nested_projects,
    )

    files = list_selected_files(selection)
    assert list_relative_names(files, nested_project) == expected


def test_changed_selection_lists_the_changed_files_when_the_project_is_nested(
    *,
    nested_project: Path,
    nested_projects: FakeProjectStore,
    nested_changed_vcs: WorkspaceVcs,
) -> None:
    selection = select_changed_files(
        config=nested_projects.resolve_config(start=nested_project),
        base_ref="HEAD",
        vcs=nested_changed_vcs,
        projects=nested_projects,
    )

    assert selection == ChangedSelection(
        files=[nested_project / "notes.txt", nested_project / "untracked.py"],
        diff_base="HEAD",
    )


def test_changed_selection_is_empty_when_nothing_changed(
    *, nested_project: Path, nested_projects: FakeProjectStore, fake_vcs: WorkspaceVcs
) -> None:
    config = nested_projects.resolve_config(start=nested_project)

    selection = select_changed_files(
        config=config, base_ref="HEAD", vcs=fake_vcs, projects=nested_projects
    )

    assert selection == EmptySelection()


def test_changed_selection_is_empty_when_every_changed_file_is_excluded(
    *,
    project_root: Path,
    nested_project: Path,
    nested_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
    nested_changed_vcs: WorkspaceVcs,
) -> None:
    config = make_config(
        root=nested_project,
        git_root=project_root,
        values=ProjectConfig(scan=ScanSettings(exclude=["**"])),
    )

    selection = select_changed_files(
        config=config,
        base_ref="HEAD",
        vcs=nested_changed_vcs,
        projects=nested_projects,
    )

    assert selection == EmptySelection()


def test_explicit_selection_works_when_the_project_has_no_git(
    *, project_root: Path, make_config: Callable[..., ResolvedConfig]
) -> None:
    plain = project_root / "plain"
    config = make_config(root=plain, git_root=None)
    projects = FakeProjectStore(configs={plain: config}, files={plain / "a.py": ""})
    assert config.git_root is None

    selection = select_files(config=config, paths=[plain / "a.py"], projects=projects)

    assert selection == ExplicitFiles(files=[plain / "a.py"])


def test_changed_selection_fails_when_the_project_has_no_git(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    fake_vcs: WorkspaceVcs,
) -> None:
    plain = project_root / "plain"
    config = make_config(root=plain, git_root=None)
    projects = FakeProjectStore(configs={plain: config})

    with pytest.raises(LintError, match="needs a git repository"):
        select_changed_files(
            config=config, base_ref=None, vcs=fake_vcs, projects=projects
        )


@pytest.mark.parametrize(
    ("line", "pattern"),
    [
        pytest.param(r"vendor\\ ", r"**/vendor\\", id="even-backslashes"),
        pytest.param(r"vendor\\\ ", r"**/vendor\\\ ", id="odd-backslashes"),
    ],
)
def test_exclusion_parse_keeps_a_trailing_space_when_it_is_escaped(
    *, line: str, pattern: str
) -> None:
    assert ExclusionPattern.parse(line) == ExclusionPattern(
        pattern=pattern, directories_only=False
    )


@pytest.mark.parametrize(
    ("pattern", "path", "hidden"),
    [
        pytest.param(r"**/vendor\\", "vendor\\/a.py", True, id="backslash"),
        pytest.param(r"**/vendor\\", "vendor\\ /a.py", False, id="backslash-space"),
        pytest.param(r"**/vendor\\\ ", "vendor\\ /a.py", True, id="space"),
        pytest.param(r"**/vendor\\\ ", "vendor\\/a.py", False, id="space-missing"),
    ],
)
def test_exclusion_hides_the_path_when_the_pattern_matches_it(
    *, pattern: str, path: str, hidden: bool
) -> None:
    exclusion = ExclusionPattern(pattern=pattern, directories_only=False)

    assert exclusion.hides(PurePosixPath(path)) is hidden
