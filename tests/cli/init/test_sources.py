import subprocess
import tomllib
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest

from rulepack.cli.commands import init as cli
from tests import publish_source, read_head_commit, run_git

from .helpers import read_tree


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
    (nested / ".rulepack.toml").write_text("packs = []\n", encoding="utf-8")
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


def test_init_writes_the_source_and_rules_folder_when_checks_and_sources_are_given(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert not (fresh_repository / "lint").exists()

    completed = run_rulepack(
        "init", "--yes", "--local-checks",
        "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert completed.returncode == 0, completed.stderr
    assert set(config) == {"packs", "sources"}
    assert set(config["sources"]["team"]) == {"git", "ref"}
    assert (fresh_repository / "lint" / "rules" / ".gitkeep").is_file()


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

    completed = run_init("--yes", "--pack", requested_pack, *init_flags)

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
    lock_file = fresh_repository / "rulepack.lock"
    assert not lock_file.exists()

    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@v1",
        "--pack", "team/python-core",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "already configured differently" in completed.stderr
    assert config_path.read_bytes() == original
    assert not lock_file.exists()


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
