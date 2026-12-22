from pathlib import Path

import pytest

from rulepack.utils import (
    format_relative_posix,
    normalize_file_key,
    resolve_path_inside,
)


def test_format_relative_posix_is_relative_when_inside_root(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "repo"
    subproject = workspace / "packages" / "api"
    outside = tmp_path / "other"

    assert format_relative_posix(path=workspace, root=workspace) == "."
    assert format_relative_posix(path=subproject, root=workspace) == "packages/api"
    assert format_relative_posix(path=outside, root=workspace) == outside.as_posix()
    assert format_relative_posix(
        path=outside, root=workspace, native_outside=True
    ) == str(outside)


def test_normalize_file_key_resolves_paths_when_relative_or_absolute(
    tmp_path: Path,
) -> None:
    repo_root = tmp_path / "repo"
    inside = repo_root / "src" / "app.py"
    outside = tmp_path / "other" / "file.py"

    assert normalize_file_key("src\\app.py", root=repo_root) == "src/app.py"
    assert normalize_file_key(inside, root=repo_root) == "src/app.py"
    assert normalize_file_key(outside, root=repo_root) == outside.resolve().as_posix()


def test_resolve_path_inside_returns_resolved_path_when_contained(
    tmp_path: Path,
) -> None:
    root = tmp_path / "source"
    root.mkdir()

    assert (
        resolve_path_inside(root=root, relative=Path("packs/a.toml"))
        == (root / "packs" / "a.toml").resolve()
    )


def test_resolve_path_inside_raises_when_path_escapes_root(tmp_path: Path) -> None:
    root = tmp_path / "source"
    root.mkdir()

    with pytest.raises(ValueError, match="escapes"):
        resolve_path_inside(root=root, relative=Path("../outside.toml"))
