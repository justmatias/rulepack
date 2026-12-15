import importlib.metadata
import os
import shutil
import stat
import subprocess
import tomllib
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest
import yaml

from rulepack.cli import init as cli
from tests import publish_source, read_head_commit, run_git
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


def test_init_rejects_the_checks_dir_when_it_is_outside_the_repo(
    run_init: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_init("--yes", "--checks-dir", "../lint")

    assert completed.returncode == 2
    assert "must be a folder inside the repo" in completed.stderr
    assert read_tree(git_repository) == {}


def test_init_writes_the_source_and_the_lock_when_a_source_is_given(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert completed.returncode == 0, completed.stderr
    assert config["sources"] == {"team": {"git": source_url, "ref": "main"}}
    assert config["packs"] == []
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()


def test_init_locks_the_root_when_called_below_a_nested_config(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    nested = fresh_repository / "nested"
    nested.mkdir()
    (nested / ".rulepack.toml").write_text('checks_dir = "missing"\n', encoding="utf-8")
    root_lock = fresh_repository / "rulepack.lock"
    assert not root_lock.exists()

    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@main",
        working_directory=nested,
    )  # fmt: skip

    assert completed.returncode == 0, completed.stderr
    assert "[sources.team]" in root_lock.read_text(encoding="utf-8")
    assert f"packs: locked 1 source(s) in {root_lock}" in completed.stderr
    assert not (nested / "rulepack.lock").exists()


def test_init_rejects_an_undeclared_source_when_config_exists(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (fresh_repository / ".rulepack.toml").write_text("[scan]\n", encoding="utf-8")

    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "does not match the existing layout" in completed.stderr
    assert not (fresh_repository / "rulepack.lock").exists()


def test_init_skips_locking_when_the_user_declines_a_retry(
    *, fresh_repository: Path, source_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    (fresh_repository / ".rulepack.toml").write_text(
        f'[sources.team]\ngit = "{source_url}"\nref = "main"\n', encoding="utf-8"
    )
    monkeypatch.chdir(fresh_repository)
    monkeypatch.setattr("sys.stdin", StringIO("n\n"))

    assert cli.main(["--source", f"team={source_url}@main"]) == 1
    assert not (fresh_repository / "rulepack.lock").exists()


def test_init_writes_valid_toml_when_the_ref_contains_astral_unicode(
    *,
    fresh_repository: Path,
    source_work: Path,
    source_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ref = "branch-\U0001f680"
    run_git(source_work, "push", "origin", f"HEAD:refs/heads/{ref}")
    monkeypatch.chdir(fresh_repository)

    assert cli.main(["--yes", "--source", f"team={source_url}@{ref}"]) == 0
    lock = tomllib.loads(
        (fresh_repository / "rulepack.lock").read_text(encoding="utf-8")
    )
    assert lock["sources"]["team"]["ref"] == ref


def test_init_keeps_checks_dir_at_the_top_level_when_checks_and_sources_are_given(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "init", "--yes", "--checks-dir", "lint",
        "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert completed.returncode == 0, completed.stderr
    assert config["checks_dir"] == "lint"
    assert set(config["sources"]["team"]) == {"git", "ref"}


def test_init_rejects_the_source_when_it_has_no_ref(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "must look like <name>=<git url>@<ref>" in completed.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()


def test_init_rejects_the_sources_when_two_share_a_name(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "init", "--yes",
        "--source", f"team={source_url}@main", "--source", f"team={source_url}@v1",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "--source names must be unique: team" in completed.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()


def test_init_finishes_the_lock_when_rerun_after_a_failed_fetch(
    *,
    fresh_repository: Path,
    source_work: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    bare = tmp_path / "later.git"
    source = f"team={bare.as_uri()}@main"
    failed = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )
    publish_source(source_work, bare)

    retried = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )

    assert failed.returncode == 2
    assert retried.returncode == 0, retried.stderr
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()


def test_init_keeps_existing_pins_when_rerun_after_the_branch_moves(
    *,
    fresh_repository: Path,
    source_work: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    source = f"team={source_url}@main"
    lock_path = fresh_repository / "rulepack.lock"
    first = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )
    assert first.returncode == 0, first.stderr
    initial_lock = lock_path.read_bytes()
    initial_commit = read_head_commit(source_work)
    assert f'commit = "{initial_commit}"'.encode() in initial_lock

    (source_work / "notes.md").write_text("# moved\n", encoding="utf-8")
    publish_source(source_work, source_work.with_suffix(".git"))
    assert read_head_commit(source_work) != initial_commit

    retried = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )

    assert retried.returncode == 0, retried.stderr
    assert "packs: locked 1 source(s)" in retried.stderr
    assert lock_path.read_bytes() == initial_lock


def test_init_leaves_lock_unchanged_when_selected_pack_cannot_build(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (fresh_repository / ".rulepack.toml").write_text(
        f'packs = ["team/missing"]\n\n[sources.team]\ngit = "{source_url}"\nref = "main"\n',
        encoding="utf-8",
    )
    lock_path = fresh_repository / "rulepack.lock"
    before_lock = b"[sources]\n"
    lock_path.write_bytes(before_lock)

    completed = run_rulepack(
        "init",
        "--yes",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

    assert completed.returncode == 2
    assert "source 'team' has no pack 'missing'" in completed.stderr
    assert lock_path.read_bytes() == before_lock


def test_init_writes_nothing_when_dry_run_is_set_with_a_source(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "init",
        "--dry-run",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

    assert completed.returncode == 0, completed.stderr
    assert "lock sources     rulepack.lock" in completed.stderr
    assert "init: dry run, nothing written" in completed.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()
    assert not (fresh_repository / "rulepack.lock").exists()


@pytest.mark.usefixtures("_write_pack_config")
def test_init_writes_nothing_when_a_pack_source_is_undeclared(
    *,
    run_init: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    init_flags: tuple[str, ...],
    requested_pack: str,
) -> None:
    before = read_tree(git_repository)

    completed = run_init(
        "--yes", "--pack", requested_pack, "--ci", "github", *init_flags
    )

    assert completed.returncode == 2
    assert "no source named 'missing'" in completed.stderr
    assert read_tree(git_repository) == before


def test_init_keeps_the_existing_files_when_a_pack_source_conflicts(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config_path = fresh_repository / ".rulepack.toml"
    original = f'[sources.team]\r\ngit = "{source_url}"\r\nref = "main"\r\n'.encode()
    config_path.write_bytes(original)
    workflow = fresh_repository / ".github/workflows/rulepack.yml"
    assert not workflow.exists()

    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@v1",
        "--pack", "team/python-core", "--ci", "github",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "already configured differently" in completed.stderr
    assert config_path.read_bytes() == original
    assert not workflow.exists()


def test_init_finishes_the_pack_selection_when_rerun_after_a_failed_fetch(
    *,
    fresh_repository: Path,
    source_work: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    bare = tmp_path / "later.git"
    arguments = (
        "init", "--yes", "--source", f"team={bare.as_uri()}@main",
        "--pack", "team/python-core",
    )  # fmt: skip
    config_path = fresh_repository / ".rulepack.toml"
    lock_path = fresh_repository / "rulepack.lock"
    assert not config_path.exists()
    assert not lock_path.exists()

    failed = run_rulepack(*arguments, working_directory=fresh_repository)
    assert failed.returncode == 2
    initial = tomllib.loads(config_path.read_bytes().decode())
    assert "sources" not in initial
    assert not initial.get("packs")
    assert not lock_path.exists()
    publish_source(source_work, bare)

    retried = run_rulepack(*arguments, working_directory=fresh_repository)

    assert retried.returncode == 0, retried.stderr
    config_bytes = config_path.read_bytes()
    lock_bytes = lock_path.read_bytes()
    config = tomllib.loads(config_bytes.decode())
    assert config["sources"]["team"] == {"git": bare.as_uri(), "ref": "main"}
    assert config["packs"] == ["team/python-core"]
    assert b"[sources.team]" in lock_bytes

    repeated = run_rulepack(*arguments, working_directory=fresh_repository)

    assert repeated.returncode == 0, repeated.stderr
    assert config_path.read_bytes() == config_bytes
    assert lock_path.read_bytes() == lock_bytes
