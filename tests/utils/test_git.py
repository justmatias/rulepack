from pathlib import Path

from rulepack.utils import find_git_root, run_git


def test_find_git_root_returns_nearest_ancestor_when_git_directory_exists(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    nested = repo / "a" / "b"
    nested.mkdir(parents=True)

    assert find_git_root(nested) == repo
    assert find_git_root(tmp_path) is None


def test_run_git_captures_stdout_when_command_succeeds(tmp_path: Path) -> None:
    completed = run_git("--version", cwd=tmp_path)

    assert completed.returncode == 0
    assert completed.stdout.startswith(b"git version ")
