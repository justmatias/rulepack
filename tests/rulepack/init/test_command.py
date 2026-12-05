import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import yaml

from tests.rulepack.init.helpers import UnusableConfig, read_tree

USER_PRE_COMMIT = (
    "# my hooks\n"
    "repos:\n"
    "  - repo: https://github.com/pre-commit/pre-commit-hooks\n"
    "    rev: v6.0.0\n"
    "    hooks:\n"
    "      - id: check-yaml\n"
    "\n"
    "default_stages: [pre-commit]\n"
)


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


def test_init_appends_hooks_when_pre_commit_config_exists(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / ".pre-commit-config.yaml").write_text(USER_PRE_COMMIT)

    run_init("--yes", "--pre-commit")

    text = (git_repository / ".pre-commit-config.yaml").read_text()
    config = yaml.safe_load(text)
    assert [repo["repo"] for repo in config["repos"]] == [
        "https://github.com/pre-commit/pre-commit-hooks",
        "https://github.com/justmatias/rulepack",
    ]
    assert config["repos"][1]["rev"].startswith("v")
    assert config["default_stages"] == ["pre-commit"]
    assert text.startswith(USER_PRE_COMMIT.split("\n\n", maxsplit=1)[0])


def test_init_creates_pre_commit_config_when_it_is_missing(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--pre-commit")

    config = yaml.safe_load((git_repository / ".pre-commit-config.yaml").read_text())
    assert config["repos"][0]["hooks"][0]["id"] == "rulepack-lint"


def test_init_skips_poe_task_when_pyproject_defines_it(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    user_pyproject = (
        '[project]\nname = "app"\n\n[tool.poe.tasks]\nlint-rules = "echo mine"\n'
    )
    (git_repository / "pyproject.toml").write_text(user_pyproject)

    run_init("--yes", "--poe")

    text = (git_repository / "pyproject.toml").read_text()
    tasks = tomllib.loads(text)["tool"]["poe"]["tasks"]
    assert text.startswith(user_pyproject)
    assert tasks["lint-rules"] == "echo mine"
    assert tasks["lint-rules-changed"]["cmd"] == "rulepack lint --changed"
    assert not (git_repository / "poe_tasks.toml").exists()


def test_init_writes_poe_tasks_file_when_pyproject_is_missing(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--poe")

    tasks = tomllib.loads((git_repository / "poe_tasks.toml").read_text())["tasks"]
    assert tasks["lint-rules"]["cmd"] == "rulepack lint"
    assert tasks["lint-rules-changed"]["cmd"] == "rulepack lint --changed"


def test_init_reports_an_error_when_pyproject_defines_poe_tasks_inline(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    user_pyproject = '[tool.poe]\ntasks = { test = "pytest" }\n'
    (git_repository / "pyproject.toml").write_text(user_pyproject)

    completed = run_init("--yes", "--poe")

    assert completed.returncode == 2
    assert "could not add the poe tasks to pyproject.toml" in completed.stderr
    assert (git_repository / "pyproject.toml").read_text() == user_pyproject


def test_init_pins_action_to_this_version_when_writing_workflow(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--ci", "github")

    workflow = yaml.safe_load(
        (git_repository / ".github" / "workflows" / "rulepack.yml").read_text()
    )
    steps = workflow["jobs"]["lint"]["steps"]
    assert steps[1]["uses"].startswith("justmatias/rulepack@v")
    assert steps[1]["with"]["mode"] == "full"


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


def test_init_reports_an_error_when_pre_commit_config_is_not_valid_yaml(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / ".pre-commit-config.yaml").write_text("repos:\n  - [unclosed\n")

    completed = run_init("--yes", "--pre-commit")

    assert completed.returncode == 2
    assert "rulepack init:" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_init_creates_local_checks_when_terminal_user_keeps_checks_here(
    run_init_in_terminal: Callable[..., int], git_repository: Path
) -> None:
    exit_code = run_init_in_terminal(answers="y\ny\n")

    assert exit_code == 0
    assert (git_repository / "lint" / "rules").is_dir()


def test_init_writes_only_config_when_terminal_user_keeps_checks_elsewhere(
    run_init_in_terminal: Callable[..., int], git_repository: Path
) -> None:
    exit_code = run_init_in_terminal(answers="n\ny\n")

    assert exit_code == 0
    assert list(read_tree(git_repository)) == [".rulepack.toml"]


def test_init_leaves_the_pre_commit_config_alone_when_it_cannot_add_the_hooks(
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    unusable_pre_commit: UnusableConfig,
) -> None:
    completed = run_init("--yes", "--pre-commit")

    assert completed.returncode == 2
    assert unusable_pre_commit.message in completed.stderr
    assert unusable_pre_commit.path.read_text() == unusable_pre_commit.content


def test_init_reports_an_error_when_pyproject_is_not_valid_toml(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / "pyproject.toml").write_text("[project\n")

    completed = run_init("--yes", "--poe")

    assert completed.returncode == 2
    assert "pyproject.toml is not valid TOML" in completed.stderr


def test_init_writes_only_missing_files_when_some_already_exist(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--pre-commit")
    before = read_tree(git_repository)

    completed = run_init("--yes", "--pre-commit", "--poe")

    after = read_tree(git_repository)
    assert completed.returncode == 0, completed.stderr
    assert set(after) - set(before) == {"poe_tasks.toml"}
    assert {path: after[path] for path in before} == before


def test_init_rejects_the_checks_dir_when_it_is_outside_the_repo(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--yes", "--checks-dir", "../lint")

    assert completed.returncode == 2
    assert "must be a folder inside the repo" in completed.stderr
    assert read_tree(git_repository) == {}
