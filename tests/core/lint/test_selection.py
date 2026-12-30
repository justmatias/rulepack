from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.errors import LintError
from rulepack.core.lint import select_scan
from rulepack.core.lint.selection import ExclusionPattern
from rulepack.core.models.config import ProjectConfig, ResolvedConfig, ScanSettings
from rulepack.core.models.lint import (
    EmptySelection,
    ExplicitFiles,
    ScanSelection,
    list_selected_files,
)
from rulepack.core.ports import WorkspaceVcs
from tests.helpers.pure import list_relative_names


def test_each_mode_selects_only_its_files_when_the_project_is_nested(
    *,
    nested_project: Path,
    nested_projects: FakeProjectStore,
    scan_selection_case: tuple[dict[str, Any], type[ScanSelection], list[str]],
    nested_changed_vcs: WorkspaceVcs,
) -> None:
    arguments, kind, expected = scan_selection_case
    config = nested_projects.resolve_config(start=nested_project)

    selection = select_scan(
        config=config, vcs=nested_changed_vcs, projects=nested_projects, **arguments
    )

    assert isinstance(selection, kind)
    files = list_selected_files(selection)
    assert list_relative_names(files, nested_project) == expected


def test_changed_selection_is_empty_when_nothing_changed(
    *, nested_project: Path, nested_projects: FakeProjectStore, fake_vcs: WorkspaceVcs
) -> None:
    config = nested_projects.resolve_config(start=nested_project)

    selection = select_scan(
        config=config,
        vcs=fake_vcs,
        projects=nested_projects,
        changed=True,
        base_ref="HEAD",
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

    selection = select_scan(
        config=config,
        vcs=nested_changed_vcs,
        projects=nested_projects,
        changed=True,
        base_ref="HEAD",
    )

    assert selection == EmptySelection()


def test_explicit_selection_works_when_the_project_has_no_git(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    fake_vcs: WorkspaceVcs,
) -> None:
    plain = project_root / "plain"
    config = make_config(root=plain, git_root=None)
    projects = FakeProjectStore(configs={plain: config}, files={plain / "a.py": ""})
    assert config.git_root is None

    selection = select_scan(
        config=config,
        vcs=fake_vcs,
        projects=projects,
        files=[plain / "a.py"],
    )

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
        select_scan(config=config, vcs=fake_vcs, projects=projects, changed=True)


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
