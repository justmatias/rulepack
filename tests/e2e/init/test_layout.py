import os
import tomllib

import pytest

from tests.e2e.helpers import CliProject, RunCommand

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
    git_project: CliProject,
    arguments: list[str],
    extra_layout: list[str],
) -> None:
    assert not read_tree(git_project.root)
    completed = git_project.run("init", *arguments)

    assert completed.returncode == 0, completed.stderr
    assert sorted(read_tree(git_project.root)) == [".rulepack.toml", *extra_layout]
    assert not tomllib.loads(git_project.read_text(".rulepack.toml"))


def test_init_writes_config_when_only_an_ast_grep_layout_exists(
    git_project: CliProject,
) -> None:
    (git_project.root / "lint" / "rules").mkdir(parents=True)
    (git_project.root / "lint" / "rule-tests").mkdir()
    sgconfig = "ruleDirs:\n  - rules\ntestConfigs:\n  - testDir: rule-tests\n"
    git_project.write_text("lint/sgconfig.yml", sgconfig)
    before = read_tree(git_project.root)

    completed = git_project.run("init")

    assert completed.returncode == 0, completed.stderr
    after = read_tree(git_project.root)
    assert set(after) - set(before) == {".rulepack.toml"}
    assert {path: after[path] for path in before} == before


@pytest.mark.parametrize(
    "init_arguments", [(), ("--local-checks",)], ids=["fresh", "local"]
)
def test_init_changes_nothing_when_run_twice(
    git_project: CliProject, init_arguments: tuple[str, ...]
) -> None:
    first = git_project.run("init", *init_arguments)
    assert first.returncode == 0, first.stderr
    before = read_tree(git_project.root)

    completed = git_project.run("init", *init_arguments)

    assert completed.returncode == 0, completed.stderr
    assert read_tree(git_project.root) == before
    assert "nothing to write" in completed.stderr


def test_init_writes_the_root_layout_when_run_below_a_nested_config(
    git_project: CliProject, run_rulepack: RunCommand
) -> None:
    nested_config = git_project.write_text("nested/.rulepack.toml", "packs = []\n")
    before = read_tree(git_project.root)
    assert before == {"nested/.rulepack.toml": "packs = []\n"}

    completed = run_rulepack("init", working_directory=nested_config.parent)

    assert completed.returncode == 0, completed.stderr
    after = read_tree(git_project.root)
    assert set(after) - set(before) == {".rulepack.toml"}
    assert {path: after[path] for path in before} == before


def test_init_uses_platform_line_endings_when_creating_config(
    git_project: CliProject,
) -> None:
    config = git_project.root / ".rulepack.toml"
    assert not config.exists()

    completed = git_project.run("init")

    assert completed.returncode == 0, completed.stderr
    comment = "# Run rulepack config to see the resolved settings."
    assert config.read_bytes() == f"{comment}{os.linesep}".encode()


def test_init_leaves_layout_as_it_is_when_config_exists(
    git_project: CliProject,
) -> None:
    git_project.write_text(".rulepack.toml", "packs = []\n")
    assert git_project.read_text(".rulepack.toml") == "packs = []\n"
    assert not (git_project.root / "lint").exists()

    completed = git_project.run("init", "--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert git_project.read_text(".rulepack.toml") == "packs = []\n"
    assert not (git_project.root / "lint").exists()
    assert completed.stderr.splitlines() == [
        "init: .rulepack.toml already exists",
        "init: nothing to write",
    ]


def test_init_preserves_placeholder_when_rules_folder_already_exists(
    git_project: CliProject,
) -> None:
    placeholder = git_project.write_text("lint/rules/.gitkeep", "keep")
    before = read_tree(git_project.root)
    assert before == {"lint/rules/.gitkeep": "keep"}

    completed = git_project.run("init", "--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert placeholder.read_text(encoding="utf-8") == "keep"
    assert (git_project.root / ".rulepack.toml").is_file()
