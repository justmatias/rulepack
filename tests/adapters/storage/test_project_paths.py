from pathlib import Path

import pytest

from tests.helpers import PROJECT_STORE


def test_locate_returns_the_nearest_git_root_ancestor_when_git_directory_exists(
    git_repository: Path,
) -> None:
    nested = git_repository / "a" / "b"
    nested.mkdir(parents=True)

    assert PROJECT_STORE.locate(nested).git_root == git_repository


@pytest.mark.usefixtures("_hide_git_directories")
def test_locate_returns_no_git_root_when_no_ancestor_has_git(tmp_path: Path) -> None:
    assert PROJECT_STORE.locate(tmp_path).git_root is None
