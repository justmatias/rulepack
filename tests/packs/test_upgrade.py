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


def test_upgrade_moves_to_the_newest_stable_version_when_ref_is_a_version(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    oldest = publish_tag("v8.0.0")
    publish_tag("v9.0.0")
    newest = publish_tag("v10.0.0")
    publish_tag("v11.0.0-rc.1")
    publish_tag("v12")
    lock_at_ref("v8.0.0")
    assert read_pin(consumer)["ref"] == "v8.0.0"

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v8.0.0 ({oldest}) -> v10.0.0 ({newest})\n"
    pin = read_pin(consumer)
    assert (pin["ref"], pin["commit"]) == ("v10.0.0", newest)
    assert 'ref = "v10.0.0"' in (consumer / ".rulepack.toml").read_text()


def test_upgrade_moves_to_the_stable_version_when_ref_is_its_prerelease(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v2.0.0-rc.1")
    publish_tag("v2.0.0")
    lock_at_ref("v2.0.0-rc.1")
    assert read_pin(consumer)["ref"] == "v2.0.0-rc.1"

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert read_pin(consumer)["ref"] == "v2.0.0"


def test_upgrade_keeps_the_version_when_every_stable_one_is_older(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v2.0.0")
    publish_tag("v1.9.0")
    lock_at_ref("v2.0.0")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


def test_upgrade_skips_source_when_ref_is_not_a_version_tag(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("release-1")
    publish_tag("v2.0.0")
    lock_at_ref("release-1")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


def test_upgrade_preserves_toml_comments_when_bumping_version_tag(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    publish_tag("v1.1.0")
    lock_at_ref("v1.0.0")
    config_file = consumer / ".rulepack.toml"
    config_file.write_text("# keep this comment\n" + config_file.read_text())

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    updated_text = config_file.read_text()
    assert updated_text.startswith("# keep this comment\n")
    assert 'ref = "v1.1.0"' in updated_text


def test_upgrade_reports_source_as_unlocked_when_it_has_no_pin(
    *,
    consumer: Path,
    lock_file: Path,
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    newest = publish_tag("v2.0.0")
    assert not lock_file.exists()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: (unlocked) -> {newest}\n"
    assert read_pin(consumer)["commit"] == newest
