import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import read_pin, read_selection_files


def test_upgrade_moves_branch_pin_when_remote_has_newer_commit(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref("main")
    old_commit = read_pin(consumer)["commit"]
    newest = publish_tag("v2.0.0")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: {old_commit} -> {newest}\n"
    assert read_pin(consumer)["commit"] == newest


def test_upgrade_changes_nothing_when_already_at_latest_commit(
    *,
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref("main")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


def test_upgrade_prints_commit_changes_and_writes_nothing_when_dry_run(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref("main")
    old_commit = read_pin(consumer)["commit"]
    newest = publish_tag("v2.0.0")
    before = read_project_files()

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Dry run, nothing written:",
        f"- team: {old_commit} -> {newest}",
    ]
    assert read_project_files() == before


@pytest.mark.usefixtures("_lock_shared_sources")
def test_upgrade_moves_only_the_named_source_when_given_a_name(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    untouched = read_pin(consumer, "untouched")
    old_team = read_pin(consumer, "team")["commit"]
    newest = publish_tag("v2.0.0")

    completed = upgrade("team")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: {old_team} -> {newest}\n"
    assert read_pin(consumer, "team")["commit"] == newest
    assert read_pin(consumer, "untouched") == untouched


def test_upgrade_preserves_files_when_proposed_pack_is_invalid(
    *,
    consumer: Path,
    publish_manifest: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref("main")
    publish_manifest('[packs.python-core]\nchecks = ["missing-check"]\n')
    before = read_selection_files(consumer)

    completed = upgrade()

    assert completed.returncode != 0
    assert read_selection_files(consumer) == before


def test_upgrade_fails_when_source_name_is_unknown(
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = upgrade("unknown")

    assert completed.returncode == 2
    assert "no git source named unknown" in completed.stderr


def test_upgrade_ignores_path_sources_when_locking_git_sources(
    *,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert not (path_consumer / "rulepack.lock").read_text().strip().endswith("local]")
