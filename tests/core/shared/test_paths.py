from pathlib import Path

from rulepack.core.shared import format_relative_posix, normalize_file_key


def test_format_relative_posix_is_relative_when_inside_root(
    tmp_path: Path,
) -> None:
    subproject = tmp_path / "packages" / "api"

    assert format_relative_posix(path=tmp_path, root=tmp_path) == "."
    assert format_relative_posix(path=subproject, root=tmp_path) == "packages/api"


def test_format_relative_posix_is_absolute_posix_when_outside_root(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "other"

    formatted = format_relative_posix(path=outside, root=tmp_path / "repo")

    assert formatted == outside.as_posix()


def test_format_relative_posix_keeps_native_form_when_requested_outside_root(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "other"

    formatted = format_relative_posix(
        path=outside, root=tmp_path / "repo", native_outside=True
    )

    assert formatted == str(outside)


def test_normalize_file_key_is_lexical_when_relative_or_absolute(
    tmp_path: Path,
) -> None:
    repo_root = tmp_path / "repo"
    inside = repo_root / "src" / "app.py"
    outside = tmp_path / "other" / "file.py"

    assert normalize_file_key("src\\app.py", root=repo_root) == "src/app.py"
    assert normalize_file_key(inside, root=repo_root) == "src/app.py"
    assert normalize_file_key(outside, root=repo_root) == outside.as_posix()
    unresolved = repo_root / "src" / ".." / "app.py"
    assert normalize_file_key(unresolved, root=repo_root) == "src/../app.py"
