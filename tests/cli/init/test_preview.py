import subprocess
from collections.abc import Callable
from pathlib import Path

from tests.init.helpers import read_tree

from .helpers import (
    InitSetup,
    UnconfirmedRun,
    find_changed_paths,
    read_previewed_changes,
)


def test_init_changes_exactly_the_previewed_files_when_confirmed(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_setup: InitSetup,
) -> None:
    preview = run_init("--dry-run", *init_setup.arguments)
    before = read_tree(git_repository)

    completed = run_init("--yes", *init_setup.arguments)

    assert preview.returncode == 0, preview.stderr
    assert completed.returncode == 0, completed.stderr
    previewed = read_previewed_changes(preview.stderr)
    assert previewed
    assert find_changed_paths(before, read_tree(git_repository)) == previewed


def test_init_changes_nothing_when_the_plan_is_not_confirmed(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_setup: InitSetup,
    unconfirmed_run: UnconfirmedRun,
) -> None:
    before = read_tree(git_repository)

    completed = run_init(
        *unconfirmed_run.flags, *init_setup.arguments, answer=unconfirmed_run.answer
    )

    assert completed.returncode == unconfirmed_run.exit_code, completed.stderr
    assert read_tree(git_repository) == before


def test_init_changes_nothing_when_rerun_with_the_same_options(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_setup: InitSetup,
) -> None:
    first = run_init("--yes", *init_setup.arguments)
    assert first.returncode == 0, first.stderr
    before = read_tree(git_repository)

    completed = run_init("--yes", *init_setup.arguments)

    assert completed.returncode == 0, completed.stderr
    assert read_tree(git_repository) == before
