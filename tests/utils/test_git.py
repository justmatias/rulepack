from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.utils import find_git_root, run_git_process


def test_find_git_root_returns_nearest_ancestor_when_git_directory_exists(
    git_repository: Path,
) -> None:
    nested = git_repository / "a" / "b"
    nested.mkdir(parents=True)

    assert find_git_root(nested) == git_repository


def test_find_git_root_returns_none_when_no_ancestor_has_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The temporary folder may itself sit inside a checkout.
    monkeypatch.setattr(Path, "exists", Mock(return_value=False))

    assert find_git_root(tmp_path) is None


def test_run_git_process_captures_stdout_when_command_succeeds(
    tmp_path: Path, output_to_files: bool
) -> None:
    completed = run_git_process(
        "--version", cwd=tmp_path, output_to_files=output_to_files
    )

    assert completed.returncode == 0
    assert completed.stdout.startswith(b"git version ")


def test_run_git_process_sends_stdin_when_given(
    git_repository: Path, output_to_files: bool
) -> None:
    completed = run_git_process(
        "hash-object",
        "--stdin",
        cwd=git_repository,
        stdin=b"hello\n",
        output_to_files=output_to_files,
    )

    assert completed.stdout.strip() == b"ce013625030ba8dba906f756967f9e9ca394464a"
