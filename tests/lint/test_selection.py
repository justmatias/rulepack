from pathlib import Path
from typing import Any

import pytest

from rulepack.config import resolve_config
from rulepack.lint import LintError, ScanSelection, select_scan
from tests import list_relative_names, run_git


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


@pytest.mark.usefixtures("_change_nested_project")
def test_staged_selection_keeps_a_file_when_only_the_index_has_it(
    nested_project: Path,
) -> None:
    index_only = nested_project / "index_only.py"
    assert not index_only.exists()
    object_id = run_git(nested_project, "rev-parse", f":./{index_only.name}").strip()

    selection = select_scan(config=resolve_config(start=nested_project), staged=True)

    assert selection == ScanSelection(
        files=[index_only], staged_blobs={index_only: object_id}
    )


def test_explicit_selection_works_when_the_project_has_no_git(
    project_without_git: Path,
) -> None:
    config = resolve_config(start=project_without_git)
    assert config.git_root is None

    selection = select_scan(config=config, files=[project_without_git / "a.py"])

    assert selection.files == [(project_without_git / "a.py").resolve()]


def test_changed_selection_fails_when_the_project_has_no_git(
    project_without_git: Path, git_selection_mode: dict[str, Any]
) -> None:
    config = resolve_config(start=project_without_git)

    with pytest.raises(LintError, match="needs a git repository"):
        select_scan(config=config, **git_selection_mode)
