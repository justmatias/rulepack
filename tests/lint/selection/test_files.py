from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from rulepack.config import resolve_config
from rulepack.lint import LintError, select_scan
from rulepack.lint.selection.files import is_hidden_by_exclusion
from tests.helpers import list_relative_names


@pytest.mark.usefixtures("_change_nested_project")
def test_each_mode_selects_only_its_files_when_the_project_is_nested(
    nested_project: Path,
    scan_selection_case: tuple[dict[str, Any], list[str] | None],
) -> None:
    arguments, expected = scan_selection_case
    config = resolve_config(start=nested_project)

    selection = select_scan(config=config, **arguments)

    files = selection.files
    assert expected == (
        None if files is None else list_relative_names(files, nested_project)
    )


def test_explicit_selection_works_when_the_project_has_no_git(
    project_without_git: Path,
) -> None:
    config = resolve_config(start=project_without_git)
    assert config.git_root is None

    selection = select_scan(config=config, files=[project_without_git / "a.py"])

    assert selection.files == [(project_without_git / "a.py").resolve()]


def test_changed_selection_fails_when_the_project_has_no_git(
    project_without_git: Path,
) -> None:
    config = resolve_config(start=project_without_git)

    with pytest.raises(LintError, match="needs a git repository"):
        select_scan(config=config, changed=True)


def test_exclusion_strips_trailing_spaces_when_preceded_by_an_even_backslash_run() -> (
    None
):
    assert is_hidden_by_exclusion(PurePosixPath("vendor\\/a.py"), r"vendor\\ ")
    assert not is_hidden_by_exclusion(PurePosixPath("vendor\\ /a.py"), r"vendor\\ ")
    assert is_hidden_by_exclusion(PurePosixPath("vendor\\ /a.py"), r"vendor\\\ ")
    assert not is_hidden_by_exclusion(PurePosixPath("vendor\\/a.py"), r"vendor\\\ ")
