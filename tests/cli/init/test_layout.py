import shutil
import stat
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.cli.commands import init as init_cli

from .helpers import read_tree


def test_init_writes_only_an_empty_config_when_local_checks_is_not_given(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    assert not read_tree(git_repository)
    completed = run_init("--yes")

    assert completed.returncode == 0, completed.stderr
    assert list(read_tree(git_repository)) == [".rulepack.toml"]
    assert not tomllib.loads((git_repository / ".rulepack.toml").read_text())


def test_init_creates_the_lint_rules_folder_and_an_empty_config_when_local_checks_is_given(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    assert not read_tree(git_repository)

    completed = run_init("--yes", "--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert sorted(read_tree(git_repository)) == [
        ".rulepack.toml",
        "lint/rules/.gitkeep",
    ]
    assert not tomllib.loads((git_repository / ".rulepack.toml").read_text())
    assert "lint: running" not in completed.stderr


def test_init_writes_config_when_only_an_ast_grep_layout_exists(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    checks = git_repository / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "rule-tests").mkdir()
    sgconfig = "ruleDirs:\n  - rules\ntestConfigs:\n  - testDir: rule-tests\n"
    (checks / "sgconfig.yml").write_text(sgconfig, encoding="utf-8")
    before = read_tree(git_repository)

    completed = run_init("--yes")

    assert completed.returncode == 0, completed.stderr
    after = read_tree(git_repository)
    assert set(after) - set(before) == {".rulepack.toml"}
    assert {path: after[path] for path in before} == before
    assert "lint: running" not in completed.stderr


def test_init_changes_nothing_when_run_twice(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_arguments: tuple[str, ...],
) -> None:
    first = run_init("--yes", *init_arguments)
    assert first.returncode == 0, first.stderr
    before = read_tree(git_repository)

    completed = run_init("--yes", *init_arguments)

    assert read_tree(git_repository) == before
    assert "nothing to write" in completed.stderr


def test_init_writes_the_root_layout_when_run_below_a_nested_config(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    nested = git_repository / "nested"
    nested.mkdir()
    (nested / ".rulepack.toml").write_text("packs = []\n", encoding="utf-8")

    completed = run_rulepack("init", "--yes", working_directory=nested)

    assert completed.returncode == 0, completed.stderr
    assert (git_repository / ".rulepack.toml").is_file()


def test_init_skips_lint_when_the_project_has_a_violation(
    *,
    git_repository: Path,
    sample_repository: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    shutil.copytree(sample_repository / "lint", git_repository / "lint")
    shutil.copy(
        sample_repository / "invalid" / "sample_error.py", git_repository / "bad.py"
    )
    assert not (git_repository / ".rulepack.toml").exists()

    completed = run_rulepack("init", "--yes", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert (git_repository / ".rulepack.toml").is_file()
    assert "sample-error" not in completed.stdout
    assert "lint: running" not in completed.stderr


def test_init_uses_normal_file_mode_when_creating_config(
    git_repository: Path, run_init: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    ordinary_file = git_repository / "ordinary.txt"
    ordinary_file.touch()

    completed = run_init("--yes")

    assert completed.returncode == 0, completed.stderr
    config = git_repository / ".rulepack.toml"
    assert stat.S_IMODE(config.stat().st_mode) == stat.S_IMODE(
        ordinary_file.stat().st_mode
    )


def test_init_writes_nothing_when_dry_run_is_set(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--dry-run", "--local-checks")

    assert completed.returncode == 0
    assert read_tree(git_repository) == {}
    assert "create           .rulepack.toml" in completed.stderr


def test_init_writes_nothing_when_not_confirmed(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init(answer="n\n")

    assert completed.returncode == 1
    assert read_tree(git_repository) == {}


def test_init_writes_the_plan_when_confirmed(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init(answer="y\n")

    assert completed.returncode == 0, completed.stderr
    assert (git_repository / ".rulepack.toml").is_file()


def test_init_leaves_layout_as_it_is_when_config_exists(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / ".rulepack.toml").write_text("packs = []\n")

    completed = run_init("--yes", "--local-checks")

    assert (git_repository / ".rulepack.toml").read_text() == "packs = []\n"
    assert not (git_repository / "lint").exists()
    assert "already exists" in completed.stderr


@pytest.mark.usefixtures("_confirm_in_terminal")
def test_init_writes_only_config_when_terminal_user_confirms(
    git_repository: Path,
) -> None:
    assert not read_tree(git_repository)
    exit_code = init_cli.main([])

    assert exit_code == 0
    assert list(read_tree(git_repository)) == [".rulepack.toml"]


def test_init_preserves_placeholder_when_rules_folder_already_exists(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    placeholder = git_repository / "lint/rules/.gitkeep"
    placeholder.parent.mkdir(parents=True)
    placeholder.write_text("keep", encoding="utf-8")
    before = read_tree(git_repository)
    assert before == {"lint/rules/.gitkeep": "keep"}

    completed = run_init("--yes", "--local-checks")

    assert completed.returncode == 0, completed.stderr
    assert placeholder.read_text(encoding="utf-8") == "keep"
    assert (git_repository / ".rulepack.toml").is_file()
