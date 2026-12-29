from pathlib import Path

import pytest

from rulepack.config import find_git_root


def test_find_git_root_returns_nearest_ancestor_when_git_directory_exists(
    git_repository: Path,
) -> None:
    nested = git_repository / "a" / "b"
    nested.mkdir(parents=True)

    assert find_git_root(nested) == git_repository


@pytest.mark.usefixtures("_hide_git_directories")
def test_find_git_root_returns_none_when_no_ancestor_has_git(tmp_path: Path) -> None:
    assert find_git_root(tmp_path) is None
