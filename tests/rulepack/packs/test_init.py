import subprocess
import tomllib
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest

from rulepack.init.command import main as run_init
from tests.rulepack.helpers import run_git
from tests.rulepack.packs.helpers import publish_source


def test_init_writes_the_source_and_the_lock_when_a_source_is_given(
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
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    nested = fresh_repository / "nested"
    nested.mkdir()
    (nested / ".rulepack.toml").write_text('checks_dir = "missing"\n', encoding="utf-8")

    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@main",
        working_directory=nested,
    )  # fmt: skip

    assert completed.returncode == 0, completed.stderr
    assert (fresh_repository / "rulepack.lock").is_file()
    assert not (nested / "rulepack.lock").exists()


def test_init_rejects_an_undeclared_source_when_config_exists(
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
    fresh_repository: Path, source_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    (fresh_repository / ".rulepack.toml").write_text(
        f'[sources.team]\ngit = "{source_url}"\nref = "main"\n', encoding="utf-8"
    )
    monkeypatch.chdir(fresh_repository)
    monkeypatch.setattr("sys.stdin", StringIO("n\n"))

    assert run_init(["--source", f"team={source_url}@main"]) == 1
    assert not (fresh_repository / "rulepack.lock").exists()


def test_init_writes_valid_toml_when_the_ref_contains_astral_unicode(
    fresh_repository: Path,
    source_work: Path,
    source_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ref = "branch-\U0001f680"
    run_git(source_work, "push", "origin", f"HEAD:refs/heads/{ref}")
    monkeypatch.chdir(fresh_repository)

    assert run_init(["--yes", "--source", f"team={source_url}@{ref}"]) == 0
    lock = tomllib.loads(
        (fresh_repository / "rulepack.lock").read_text(encoding="utf-8")
    )
    assert lock["sources"]["team"]["ref"] == ref


def test_init_keeps_checks_dir_at_the_top_level_when_checks_and_sources_are_given(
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
