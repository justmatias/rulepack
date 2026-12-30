from pathlib import Path

import pytest

from rulepack.core.shared import normalize_file_key
from tests.helpers.integration import PROJECT_STORE, symlink_or_skip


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


def test_filter_returns_relative_keys_when_the_project_root_is_a_symlink(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    symlinked = tmp_path / "symlinked"
    symlink_or_skip(link=symlinked, target=project, target_is_directory=True)

    config = PROJECT_STORE.resolve_config(start=symlinked)
    through_link = symlinked / "untracked.py"
    assert normalize_file_key(through_link, root=config.root) != "untracked.py"

    [resolved] = PROJECT_STORE.filter_existing_files([through_link])

    assert normalize_file_key(resolved, root=config.root) == "untracked.py"


def test_read_source_lines_returns_utf8_lines_when_file_exists(
    tmp_path: Path,
) -> None:
    existing = tmp_path / "sample.py"
    existing.write_text("first\nsecond\n", encoding="utf-8")

    assert PROJECT_STORE.read_source_lines(existing) == ["first", "second"]


def test_read_source_lines_returns_empty_when_file_is_missing(tmp_path: Path) -> None:
    assert PROJECT_STORE.read_source_lines(tmp_path / "missing.py") == []
