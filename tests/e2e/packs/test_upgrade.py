from tests.core.packs import UnbuildablePack

from .helpers import PackProject, PackSource

REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


def test_upgrade_moves_branch_pin_when_remote_has_newer_commit(
    consumer_project: PackProject, pack_source: PackSource
) -> None:
    consumer_project.lock_at_ref("main")
    old_commit = consumer_project.read_pin()["commit"]
    newest = pack_source.publish_tags("v2.0.0")["v2.0.0"]

    completed = consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: {old_commit} -> {newest}\n"
    assert consumer_project.read_pin()["commit"] == newest


def test_upgrade_says_nothing_to_upgrade_when_the_locked_ref_cannot_move(
    locked_project: PackProject,
) -> None:
    before = locked_project.read_files(".rulepack.toml", "rulepack.lock")

    completed = locked_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert locked_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_moves_to_the_newest_stable_version_when_ref_is_a_version(
    consumer_project: PackProject, pack_source: PackSource
) -> None:
    commits = pack_source.publish_tags(
        "v8.0.0", "v9.0.0", "v10.0.0", "v11.0.0-rc.1", "v12"
    )
    oldest, newest = commits["v8.0.0"], commits["v10.0.0"]
    consumer_project.lock_at_ref("v8.0.0")
    assert consumer_project.read_pin()["ref"] == "v8.0.0"

    completed = consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v8.0.0 ({oldest}) -> v10.0.0 ({newest})\n"
    pin = consumer_project.read_pin()
    assert (pin["ref"], pin["commit"]) == ("v10.0.0", newest)
    assert 'ref = "v10.0.0"' in consumer_project.read_text(".rulepack.toml")


def test_upgrade_reports_config_only_ref_move_and_writes_nothing_when_dry_run(
    consumer_project: PackProject, drifted_config_commit: str
) -> None:
    before = consumer_project.read_files(".rulepack.toml", "rulepack.lock")

    completed = consumer_project.run("packs", "upgrade", "--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        "Dry run, nothing written:\n"
        f"- team: v1.0.0 -> v2.0.0 (lock unchanged at {drifted_config_commit})\n"
    )
    assert consumer_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_reports_config_ref_when_it_differs_from_the_previous_pin(
    *,
    consumer_project: PackProject,
    pack_source: PackSource,
    drifted_config_commit: str,
) -> None:
    newest = pack_source.publish_tags("v3.0.0")["v3.0.0"]
    assert 'ref = "v1.0.0"' in consumer_project.read_text(".rulepack.toml")

    completed = consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        f"- team: v2.0.0 ({drifted_config_commit}) -> v3.0.0 ({newest}) "
        "(config: v1.0.0 -> v3.0.0)\n"
    )
    pin = consumer_project.read_pin()
    assert (pin["ref"], pin["commit"]) == ("v3.0.0", newest)


def test_upgrade_reports_source_as_unlocked_when_it_has_no_pin(
    consumer_project: PackProject, pack_source: PackSource
) -> None:
    newest = pack_source.publish_tags("v2.0.0")["v2.0.0"]
    assert not (consumer_project.root / "rulepack.lock").exists()

    completed = consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: (unlocked) -> {newest}\n"
    assert consumer_project.read_pin()["commit"] == newest


def test_upgrade_reports_ref_move_when_source_has_no_pin(
    consumer_project: PackProject, pack_source: PackSource
) -> None:
    newest = pack_source.publish_tags("v1.0.0", "v2.0.0")["v2.0.0"]
    consumer_project.set_ref("v1.0.0")
    assert not (consumer_project.root / "rulepack.lock").exists()

    completed = consumer_project.run("packs", "upgrade")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v1.0.0 (unlocked) -> v2.0.0 ({newest})\n"
    assert consumer_project.read_pin()["ref"] == "v2.0.0"


def test_upgrade_saves_nothing_when_the_new_commit_cannot_build_a_selected_pack(
    *,
    locked_project: PackProject,
    pack_source: PackSource,
    pin_moving_arguments: list[str],
    unbuildable_pack: UnbuildablePack,
) -> None:
    before = locked_project.read_files(".rulepack.toml", "rulepack.lock")
    pack_source.publish_manifest(unbuildable_pack.manifest)

    completed = locked_project.run("packs", *pin_moving_arguments)

    assert completed.returncode == 2
    assert unbuildable_pack.error in completed.stderr
    assert not completed.stdout
    assert locked_project.read_files(".rulepack.toml", "rulepack.lock") == before


def test_upgrade_moves_the_pin_when_the_locked_commit_cannot_build_a_pack(
    *,
    locked_project: PackProject,
    pack_source: PackSource,
    pin_moving_arguments: list[str],
    unbuildable_pack: UnbuildablePack,
) -> None:
    original_head = pack_source.head
    unbuildable_pin = pack_source.publish_manifest(unbuildable_pack.manifest)
    locked_project.replace_text(
        relative="rulepack.lock", old=original_head, new=unbuildable_pin
    )
    before = locked_project.read_files(".rulepack.toml", "rulepack.lock")
    assert f'commit = "{unbuildable_pin}"'.encode() in before[1]
    repaired = pack_source.publish_manifest(REPAIRED_MANIFEST)

    completed = locked_project.run("packs", *pin_moving_arguments)

    assert completed.returncode == 0, completed.stderr
    after = locked_project.read_files(".rulepack.toml", "rulepack.lock")
    is_dry_run = "--dry-run" in pin_moving_arguments
    assert (after == before) is is_dry_run
    expected = unbuildable_pin if is_dry_run else repaired
    assert f'commit = "{expected}"'.encode() in after[1]
