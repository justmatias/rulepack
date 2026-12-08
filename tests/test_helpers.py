from pathlib import Path

from tests.helpers import find_git_maintenance_locks_to_ignore


def test_find_git_maintenance_locks_to_ignore_when_directory_is_git_objects() -> None:
    git_objects = Path("repository") / ".git" / "objects"

    assert find_git_maintenance_locks_to_ignore(
        str(git_objects), ["maintenance.lock", "pack-a.pack"]
    ) == {"maintenance.lock"}
    assert (
        find_git_maintenance_locks_to_ignore(str(Path("repository")), ["rulepack.lock"])
        == set()
    )
