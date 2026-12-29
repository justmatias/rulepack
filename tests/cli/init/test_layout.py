import os
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand

from .helpers import read_tree


@pytest.mark.parametrize(
    ("arguments", "extra_layout"),
    [
        pytest.param([], [], id="no-local-checks"),
        pytest.param(["--local-checks"], ["lint/rules/.gitkeep"], id="local-checks"),
    ],
)
def test_init_writes_an_empty_config_when_run_with_or_without_local_checks(
    *,
    run_init: RunCommand,
    git_repository: Path,
    arguments: list[str],
    extra_layout: list[str],
) -> None:
    assert not read_tree(git_repository)
    completed = run_init(*arguments)

    assert completed.returncode == 0, completed.stderr
    assert sorted(read_tree(git_repository)) == [".rulepack.toml", *extra_layout]
    assert not tomllib.loads((git_repository / ".rulepack.toml").read_text())


def test_init_writes_config_when_only_an_ast_grep_layout_exists(
    run_init: RunCommand, git_repository: Path
) -> None:
    checks = git_repository / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "rule-tests").mkdir()
    sgconfig = "ruleDirs:\n  - rules\ntestConfigs:\n  - testDir: rule-tests\n"
    (checks / "sgconfig.yml").write_text(sgconfig, encoding="utf-8")
    before = read_tree(git_repository)

    completed = run_init()

    assert completed.returncode == 0, completed.stderr
    after = read_tree(git_repository)
    assert set(after) - set(before) == {".rulepack.toml"}
    assert {path: after[path] for path in before} == before


@pytest.mark.parametrize(
    "init_arguments", [(), ("--local-checks",)], ids=["fresh", "local"]
)
def test_init_changes_nothing_when_run_twice(
    *, run_init: RunCommand, git_repository: Path, init_arguments: tuple[str, ...]
) -> None:
    first = run_init(*init_arguments)
    assert first.returncode == 0, first.stderr
    before = read_tree(git_repository)

    completed = run_init(*init_arguments)

    assert read_tree(git_repository) == before
    assert "nothing to write" in completed.stderr


def test_init_writes_the_root_layout_when_run_below_a_nested_config(
    git_repository: Path, run_rulepack: RunCommand
) -> None:
    nested = git_repository / "nested"
    nested.mkdir()
    (nested / ".rulepack.toml").write_text("packs = []\n", encoding="utf-8")

    completed = run_rulepack("init", working_directory=nested)

    assert completed.returncode == 0, completed.stderr
    assert (git_repository / ".rulepack.toml").is_file()


def test_init_uses_platform_line_endings_when_creating_config(
    git_repository: Path, run_init: RunCommand
) -> None:
    config = git_repository / ".rulepack.toml"
    assert not config.exists()

    completed = run_init()

    assert completed.returncode == 0, completed.stderr
    comment = "# Run rulepack config to see the resolved settings."
    assert config.read_bytes() == f"{comment}{os.linesep}".encode()


def test_init_leaves_layout_as_it_is_when_config_exists(
    run_init: RunCommand, git_repository: Path
) -> None:
    (git_repository / ".rulepack.toml").write_text("packs = []\n")

    completed = run_init("--local-checks")

    assert (git_repository / ".rulepack.toml").read_text() == "packs = []\n"
    assert not (git_repository / "lint").exists()
    assert completed.stderr.splitlines() == [
        "init: .rulepack.toml already exists",
        "init: nothing to write",
    ]


def test_init_preserves_placeholder_when_rules_folder_already_exists(
    run_init: RunCommand, git_repository: Path
) -> None:
    placeholder = git_repository / "lint/rules/.gitkeep"
    placeholder.parent.mkdir(parents=True)
    placeholder.write_text("keep", encoding="utf-8")
    before = read_tree(git_repository)
    assert before == {"lint/rules/.gitkeep": "keep"}

    completed = run_init("--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert placeholder.read_text(encoding="utf-8") == "keep"
    assert (git_repository / ".rulepack.toml").is_file()


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param([], id="no-local-checks"),
        pytest.param(["--local-checks"], id="local-checks"),
    ],
)
def test_init_leaves_target_unwritten_when_config_is_a_dangling_symlink(
    *,
    run_init: RunCommand,
    git_repository: Path,
    outside_target: Path,
    link_to_outside: Callable[[str], Path],
    arguments: list[str],
) -> None:
    link = link_to_outside(".rulepack.toml")
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()

    completed = run_init(*arguments)

    assert completed.returncode == 0, completed.stderr
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()
    assert not (git_repository / "lint").exists()
    assert completed.stderr.splitlines() == [
        "init: .rulepack.toml already exists",
        "init: nothing to write",
    ]


def test_init_leaves_target_unwritten_when_placeholder_is_a_dangling_symlink(
    *,
    run_init: RunCommand,
    git_repository: Path,
    outside_target: Path,
    link_to_outside: Callable[[str], Path],
) -> None:
    link = link_to_outside("lint/rules/.gitkeep")
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()
    assert not (git_repository / ".rulepack.toml").exists()

    completed = run_init("--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()
    assert (git_repository / ".rulepack.toml").is_file()
