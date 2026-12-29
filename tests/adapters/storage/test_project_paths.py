from pathlib import Path

import pytest

from tests.helpers.integration import PROJECT_STORE


def test_locate_returns_the_nearest_git_root_ancestor_when_git_directory_exists(
    git_repository: Path,
) -> None:
    nested = git_repository / "a" / "b"
    nested.mkdir(parents=True)

    assert PROJECT_STORE.locate(nested).git_root == git_repository


@pytest.mark.usefixtures("_hide_git_directories")
def test_locate_returns_no_git_root_when_no_ancestor_has_git(tmp_path: Path) -> None:
    assert PROJECT_STORE.locate(tmp_path).git_root is None


def test_filter_returns_each_file_once_when_paths_repeat_or_are_not_files(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    file = tmp_path / "a.py"
    file.write_text("", encoding="utf-8")

    kept = PROJECT_STORE.filter_existing_files([
        file,
        folder / ".." / "a.py",
        folder,
        tmp_path / "missing.py",
    ])

    assert kept == [file.resolve()]
