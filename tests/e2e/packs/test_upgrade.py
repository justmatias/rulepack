from unittest.mock import MagicMock

import pytest

from tests.e2e.helpers import assert_operational_error

from .helpers import (
    PackProject,
    PackSource,
    UnbuildablePack,
    assert_lock_read_once,
)

REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


def test_upgrade_moves_branch_pin_when_remote_has_newer_commit(
    pack_consumer_project: PackProject, pack_source: PackSource
) -> None:
    pack_consumer_project.lock_at_ref("main")
    old_commit = pack_consumer_project.read_pin()["commit"]
    newest = pack_source.publish_tags("v2.0.0")["v2.0.0"]

    completed = pack_consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: {old_commit} -> {newest}\n"
    assert pack_consumer_project.read_pin()["commit"] == newest


def test_upgrade_says_nothing_to_upgrade_when_the_locked_ref_cannot_move(
    locked_pack_project: PackProject,
) -> None:
    before = locked_pack_project.read_files(".rulepack.toml", "rulepack.lock")

    completed = locked_pack_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert locked_pack_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_drops_a_source_when_it_is_no_longer_configured(
    locked_pack_project: PackProject, pack_source: PackSource
) -> None:
    with_one_source = locked_pack_project.read_files("rulepack.lock")
    config = locked_pack_project.read_text(".rulepack.toml")
    locked_pack_project.append_git_sources(url=pack_source.url, refs={"two": "main"})
    assert locked_pack_project.run("packs", "lock").returncode == 0
    locked_pack_project.write_text(".rulepack.toml", config)
    assert "[sources.two]" in locked_pack_project.read_text("rulepack.lock")

    completed = locked_pack_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- two: main ({pack_source.head}) -> removed\n"
    assert locked_pack_project.read_files("rulepack.lock") == with_one_source


def test_upgrade_moves_to_the_newest_stable_version_when_ref_is_a_version(
    pack_consumer_project: PackProject, pack_source: PackSource
) -> None:
    commits = pack_source.publish_tags(
        "v8.0.0", "v9.0.0", "v10.0.0", "v11.0.0-rc.1", "v12"
    )
    oldest, newest = commits["v8.0.0"], commits["v10.0.0"]
    pack_consumer_project.lock_at_ref("v8.0.0")
    assert pack_consumer_project.read_pin()["ref"] == "v8.0.0"

    completed = pack_consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v8.0.0 ({oldest}) -> v10.0.0 ({newest})\n"
    pin = pack_consumer_project.read_pin()
    assert (pin["ref"], pin["commit"]) == ("v10.0.0", newest)
    assert 'ref = "v10.0.0"' in pack_consumer_project.read_text(".rulepack.toml")


def test_upgrade_reports_config_only_ref_move_and_writes_nothing_when_dry_run(
    pack_consumer_project: PackProject, drifted_config_commit: str
) -> None:
    before = pack_consumer_project.read_files(".rulepack.toml", "rulepack.lock")

    completed = pack_consumer_project.run("packs", "upgrade", "--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        "Dry run, nothing written:\n"
        f"- team: v1.0.0 -> v2.0.0 (lock unchanged at {drifted_config_commit})\n"
    )
    assert pack_consumer_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_reports_config_ref_when_it_differs_from_the_previous_pin(
    *,
    pack_consumer_project: PackProject,
    pack_source: PackSource,
    drifted_config_commit: str,
) -> None:
    newest = pack_source.publish_tags("v3.0.0")["v3.0.0"]
    assert 'ref = "v1.0.0"' in pack_consumer_project.read_text(".rulepack.toml")

    completed = pack_consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        f"- team: v2.0.0 ({drifted_config_commit}) -> v3.0.0 ({newest}) "
        "(config: v1.0.0 -> v3.0.0)\n"
    )
    pin = pack_consumer_project.read_pin()
    assert (pin["ref"], pin["commit"]) == ("v3.0.0", newest)


def test_upgrade_reports_source_as_unlocked_when_it_has_no_pin(
    pack_consumer_project: PackProject, pack_source: PackSource
) -> None:
    newest = pack_source.publish_tags("v2.0.0")["v2.0.0"]
    assert not (pack_consumer_project.root / "rulepack.lock").exists()

    completed = pack_consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: (unlocked) -> {newest}\n"
    assert pack_consumer_project.read_pin()["commit"] == newest


def test_upgrade_reports_ref_move_when_source_has_no_pin(
    pack_consumer_project: PackProject, pack_source: PackSource
) -> None:
    newest = pack_source.publish_tags("v1.0.0", "v2.0.0")["v2.0.0"]
    pack_consumer_project.set_ref("v1.0.0")
    assert not (pack_consumer_project.root / "rulepack.lock").exists()

    completed = pack_consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v1.0.0 (unlocked) -> v2.0.0 ({newest})\n"
    assert pack_consumer_project.read_pin()["ref"] == "v2.0.0"


@pytest.mark.usefixtures("_install_read_text_spy")
def test_reads_lock_once_when_previewing_pack_changes(
    pack_consumer_project: PackProject, read_text_spy: MagicMock
) -> None:
    lock_file = pack_consumer_project.write_text("rulepack.lock", "[sources]\n")
    before = lock_file.read_bytes()
    assert before.decode().splitlines() == ["[sources]"]

    completed = pack_consumer_project.run("packs", "upgrade", "--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert lock_file.read_bytes() == before
    assert_lock_read_once(lock_file, read_text_spy)


def test_upgrade_saves_nothing_when_the_new_commit_cannot_build_a_selected_pack(
    *,
    locked_pack_project: PackProject,
    pack_source: PackSource,
    pin_moving_arguments: list[str],
    unbuildable_pack: UnbuildablePack,
) -> None:
    before = locked_pack_project.read_files(".rulepack.toml", "rulepack.lock")
    pack_source.publish_manifest(unbuildable_pack.manifest)

    completed = locked_pack_project.run("packs", *pin_moving_arguments)

    assert_operational_error(completed, unbuildable_pack.error)
    assert locked_pack_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_moves_the_pin_when_the_locked_commit_cannot_build_a_pack(
    *,
    locked_pack_project: PackProject,
    pack_source: PackSource,
    pin_moving_arguments: list[str],
    unbuildable_pack: UnbuildablePack,
) -> None:
    original_head = pack_source.head
    unbuildable_pin = pack_source.publish_manifest(unbuildable_pack.manifest)
    locked_pack_project.replace_text(
        relative="rulepack.lock", old=original_head, new=unbuildable_pin
    )
    before = locked_pack_project.read_files(".rulepack.toml", "rulepack.lock")
    assert f'commit = "{unbuildable_pin}"'.encode() in before[1]
    repaired = pack_source.publish_manifest(REPAIRED_MANIFEST)

    completed = locked_pack_project.run("packs", *pin_moving_arguments)

    assert completed.returncode == 0, completed.stderr
    after = locked_pack_project.read_files(".rulepack.toml", "rulepack.lock")
    is_dry_run = "--dry-run" in pin_moving_arguments
    assert (after == before) is is_dry_run
    expected = unbuildable_pin if is_dry_run else repaired
    assert f'commit = "{expected}"'.encode() in after[1]
