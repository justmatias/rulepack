import importlib.metadata
import os
import stat
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from tests.init.helpers import EditedFile, UnusableConfig, read_tree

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


@pytest.mark.usefixtures("_fail_pre_commit_replacement")
def test_init_keeps_original_when_pre_commit_replacement_fails(
    git_repository: Path, run_init_in_terminal: Callable[..., int]
) -> None:
    config = git_repository / ".pre-commit-config.yaml"
    config.write_text(USER_PRE_COMMIT, encoding="utf-8")
    original = config.read_bytes()
    assert original == USER_PRE_COMMIT.replace("\n", os.linesep).encode("utf-8")

    with pytest.raises(PermissionError, match="replacement denied"):
        run_init_in_terminal("--yes", "--pre-commit", answers="")

    assert config.read_bytes() == original
    assert not list(git_repository.glob("*.tmp"))


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX modes")
def test_init_preserves_pre_commit_mode_when_appending_hooks(
    git_repository: Path, run_init: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config = git_repository / ".pre-commit-config.yaml"
    config.write_text(USER_PRE_COMMIT, encoding="utf-8")
    config.chmod(0o640)
    assert stat.S_IMODE(config.stat().st_mode) == 0o640

    completed = run_init("--yes", "--pre-commit")

    assert completed.returncode == 0, completed.stderr
    assert stat.S_IMODE(config.stat().st_mode) == 0o640


def test_init_updates_the_target_when_pre_commit_config_is_linked(
    git_repository: Path, run_init: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    target = git_repository / "hooks.yaml"
    target.write_text(USER_PRE_COMMIT, encoding="utf-8")
    config = git_repository / ".pre-commit-config.yaml"
    try:
        config.symlink_to(target.name)
    except OSError:
        pytest.skip("this system cannot create symlinks")
    assert config.is_symlink()

    completed = run_init("--yes", "--pre-commit")

    assert completed.returncode == 0, completed.stderr
    assert config.is_symlink()
    assert b"https://github.com/justmatias/rulepack" in target.read_bytes()


def test_init_creates_pre_commit_config_when_it_is_missing(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--pre-commit")

    content = (git_repository / ".pre-commit-config.yaml").read_bytes()
    assert content.startswith(f"repos:{os.linesep}".encode())
    config = yaml.safe_load(content)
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


def test_init_pins_cli_to_this_version_when_writing_workflow(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--ci", "github")

    workflow = yaml.safe_load(
        (git_repository / ".github" / "workflows" / "rulepack.yml").read_text()
    )
    version = importlib.metadata.version("rulepack")
    command = f"uvx --from git+https://github.com/justmatias/rulepack@v{version}"
    assert [step.get("run") for step in workflow["jobs"]["lint"]["steps"][-2:]] == [
        f"{command} rulepack lint",
        f"{command} rulepack test",
    ]


def test_init_reports_an_error_when_pre_commit_config_is_not_valid_yaml(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / ".pre-commit-config.yaml").write_text("repos:\n  - [unclosed\n")

    completed = run_init("--yes", "--pre-commit")

    assert completed.returncode == 2
    assert "rulepack init:" in completed.stderr
    assert "Traceback" not in completed.stderr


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


def test_init_reports_the_file_when_it_is_not_utf8(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    edited_file: EditedFile,
) -> None:
    invalid = b"# caf\xe9\n"
    edited_file.path.write_bytes(invalid)

    completed = run_init("--yes", edited_file.option)

    assert completed.returncode == 2
    assert f"{edited_file.path.name} is not valid UTF-8" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert edited_file.path.read_bytes() == invalid


def test_init_writes_only_missing_files_when_some_already_exist(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    run_init("--yes", "--pre-commit")
    before = read_tree(git_repository)
    pre_commit = git_repository / ".pre-commit-config.yaml"
    pre_commit_before = pre_commit.stat()
    pre_commit_bytes = pre_commit.read_bytes()

    completed = run_init("--yes", "--pre-commit", "--poe")

    after = read_tree(git_repository)
    assert completed.returncode == 0, completed.stderr
    assert set(after) - set(before) == {"poe_tasks.toml"}
    assert {path: after[path] for path in before} == before
    assert pre_commit.read_bytes() == pre_commit_bytes
    assert pre_commit.stat().st_mtime_ns == pre_commit_before.st_mtime_ns
