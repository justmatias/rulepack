import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.config import resolve_config
from tests.init.helpers import read_tree


def test_init_writes_only_a_config_that_passes_lint_when_checks_dir_is_not_given(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--yes")

    assert completed.returncode == 0, completed.stderr
    assert list(read_tree(git_repository)) == [".rulepack.toml"]
    assert "checks_dir" not in (git_repository / ".rulepack.toml").read_text()


def test_init_creates_local_checks_that_pass_lint_when_checks_dir_is_given(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--yes", "--checks-dir", "lint")

    assert completed.returncode == 0, completed.stderr
    assert sorted(read_tree(git_repository)) == [
        ".rulepack.toml",
        "lint/rule-tests/.gitkeep",
        "lint/rules/.gitkeep",
    ]
    assert "lint: scan OK" in completed.stderr


def test_init_writes_checks_folder_to_config_when_it_is_given(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--checks-dir", "checks")

    config = (git_repository / ".rulepack.toml").read_text(encoding="utf-8")
    assert 'checks_dir = "checks"' in config
    assert (git_repository / "checks" / "rules").is_dir()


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
    assert "lint: scan OK" in completed.stderr


def test_init_changes_nothing_when_run_twice(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--pre-commit", "--ci", "github", "--poe")
    before = read_tree(git_repository)

    completed = run_init("--yes", "--pre-commit", "--ci", "github", "--poe")

    assert read_tree(git_repository) == before
    assert "nothing to write" in completed.stderr


def test_init_verifies_the_root_layout_when_run_below_a_nested_config(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    nested = git_repository / "nested"
    nested.mkdir()
    (nested / ".rulepack.toml").write_text('checks_dir = "missing"\n', encoding="utf-8")

    completed = run_rulepack("init", "--yes", working_directory=nested)

    assert completed.returncode == 0, completed.stderr
    assert "no local checks in lint/" in completed.stderr


def test_init_exits_one_when_the_post_init_scan_finds_a_violation(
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

    assert completed.returncode == 1
    assert (git_repository / ".rulepack.toml").is_file()
    assert "sample-error" in completed.stdout
    assert "lint: scan FAILED" in completed.stderr


def test_init_exits_two_when_the_post_init_scan_configuration_is_invalid(
    git_repository: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    checks = git_repository / "lint"
    checks.mkdir()
    (checks / "sgconfig.yml").write_text("ruleDirs: 1\n", encoding="utf-8")
    assert not (git_repository / ".rulepack.toml").exists()

    completed = run_rulepack("init", "--yes", working_directory=git_repository)

    assert completed.returncode == 2
    assert (git_repository / ".rulepack.toml").is_file()
    assert "rulepack lint:" in completed.stderr
    assert "Traceback" not in completed.stderr


@pytest.mark.usefixtures("_write_personal_rule")
def test_init_ignores_personal_rules_when_user_rules_exist(
    *,
    git_repository: Path,
    sample_repository: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    shutil.copy(
        sample_repository / "invalid" / "sample_error.py", git_repository / "bad.py"
    )

    completed = run_rulepack(
        "init", "--yes", "--checks-dir", "lint", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    assert "lint: scan OK" in completed.stderr
    assert "sample-error" not in completed.stdout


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
    completed = run_init("--dry-run", "--pre-commit", "--poe")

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
    (git_repository / ".rulepack.toml").write_text('checks_dir = "checks"\n')

    completed = run_init("--yes", "--checks-dir", "lint")

    assert (git_repository / ".rulepack.toml").read_text() == (
        'checks_dir = "checks"\n'
    )
    assert not (git_repository / "lint").exists()
    assert "already exists" in completed.stderr


def test_init_offers_and_creates_the_discovered_checks_dir_when_terminal_user_agrees(
    *,
    run_init_in_terminal: Callable[..., int],
    git_repository: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    discovered = resolve_config(start=git_repository).values.checks_dir
    assert not discovered.exists()

    exit_code = run_init_in_terminal(answers="y\ny\n")

    assert exit_code == 0
    folder = discovered.relative_to(git_repository.resolve()).as_posix()
    assert f"Keep this repo's own checks in {folder}/?" in capsys.readouterr().err
    assert (discovered / "rules").is_dir()
    assert (discovered / "rule-tests").is_dir()


def test_init_writes_only_config_when_terminal_user_keeps_checks_elsewhere(
    run_init_in_terminal: Callable[..., int], git_repository: Path
) -> None:
    exit_code = run_init_in_terminal(answers="n\ny\n")

    assert exit_code == 0
    assert list(read_tree(git_repository)) == [".rulepack.toml"]


def test_init_rejects_the_checks_dir_when_it_is_outside_the_repo(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--yes", "--checks-dir", "../lint")

    assert completed.returncode == 2
    assert "must be a folder inside the repo" in completed.stderr
    assert read_tree(git_repository) == {}
