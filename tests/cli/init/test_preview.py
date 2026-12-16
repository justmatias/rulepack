import subprocess
from collections.abc import Callable
from pathlib import Path

from tests.init.helpers import read_tree

from .helpers import UnconfirmedRun, find_changed_paths, read_previewed_changes


def test_init_changes_exactly_the_previewed_files_when_confirmed(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_arguments: tuple[str, ...],
) -> None:
    before = read_tree(git_repository)

    completed = run_init(*init_arguments, answer="y\n")

    assert completed.returncode == 0, completed.stderr
    previewed = read_previewed_changes(completed.stderr)
    assert previewed
    assert find_changed_paths(before, read_tree(git_repository)) == previewed


def test_init_changes_nothing_when_the_plan_is_not_confirmed(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_arguments: tuple[str, ...],
    unconfirmed_run: UnconfirmedRun,
) -> None:
    before = read_tree(git_repository)

    completed = run_init(
        *unconfirmed_run.flags, *init_arguments, answer=unconfirmed_run.answer
    )

    assert completed.returncode == unconfirmed_run.exit_code, completed.stderr
    assert read_tree(git_repository) == before


def test_init_changes_nothing_when_rerun_with_the_same_options(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_arguments: tuple[str, ...],
) -> None:
    first = run_init("--yes", *init_arguments)
    assert first.returncode == 0, first.stderr
    before = read_tree(git_repository)

    completed = run_init("--yes", *init_arguments)

    assert completed.returncode == 0, completed.stderr
    assert read_tree(git_repository) == before
