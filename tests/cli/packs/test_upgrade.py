import subprocess
from collections.abc import Callable
from pathlib import Path

from tests.cli.helpers import RunCommand
from tests.core.packs import UnbuildablePack

from .helpers import read_pin

REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


def test_upgrade_moves_branch_pin_when_remote_has_newer_commit(
    *,
    consumer: Path,
    publish_tags: Callable[..., dict[str, str]],
    lock_at_ref: Callable[[str], None],
    upgrade: RunCommand,
) -> None:
    lock_at_ref("main")
    old_commit = read_pin(consumer)["commit"]
    newest = publish_tags("v2.0.0")["v2.0.0"]

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: {old_commit} -> {newest}\n"
    assert read_pin(consumer)["commit"] == newest


def test_upgrade_says_nothing_to_upgrade_when_the_locked_ref_cannot_move(
    *,
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: RunCommand,
) -> None:
    lock_at_ref("main")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


def test_upgrade_moves_to_the_newest_stable_version_when_ref_is_a_version(
    *,
    consumer: Path,
    publish_tags: Callable[..., dict[str, str]],
    lock_at_ref: Callable[[str], None],
    upgrade: RunCommand,
) -> None:
    commits = publish_tags("v8.0.0", "v9.0.0", "v10.0.0", "v11.0.0-rc.1", "v12")
    oldest, newest = commits["v8.0.0"], commits["v10.0.0"]
    lock_at_ref("v8.0.0")
    assert read_pin(consumer)["ref"] == "v8.0.0"

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v8.0.0 ({oldest}) -> v10.0.0 ({newest})\n"
    pin = read_pin(consumer)
    assert (pin["ref"], pin["commit"]) == ("v10.0.0", newest)
    assert 'ref = "v10.0.0"' in (consumer / ".rulepack.toml").read_text()


def test_upgrade_reports_config_only_ref_move_and_writes_nothing_when_dry_run(
    *,
    drifted_config_commit: str,
    read_project_files: Callable[[], list[bytes]],
    upgrade: RunCommand,
) -> None:
    before = read_project_files()

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        "Dry run, nothing written:\n"
        f"- team: v1.0.0 -> v2.0.0 (lock unchanged at {drifted_config_commit})\n"
    )
    assert read_project_files() == before


def test_upgrade_reports_config_ref_when_it_differs_from_the_previous_pin(
    *,
    consumer: Path,
    drifted_config_commit: str,
    publish_tags: Callable[..., dict[str, str]],
    upgrade: RunCommand,
) -> None:
    newest = publish_tags("v3.0.0")["v3.0.0"]
    assert 'ref = "v1.0.0"' in (consumer / ".rulepack.toml").read_text(encoding="utf-8")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        f"- team: v2.0.0 ({drifted_config_commit}) -> v3.0.0 ({newest}) "
        "(config: v1.0.0 -> v3.0.0)\n"
    )
    pin = read_pin(consumer)
    assert (pin["ref"], pin["commit"]) == ("v3.0.0", newest)


def test_upgrade_reports_source_as_unlocked_when_it_has_no_pin(
    *,
    consumer: Path,
    lock_file: Path,
    publish_tags: Callable[..., dict[str, str]],
    upgrade: RunCommand,
) -> None:
    newest = publish_tags("v2.0.0")["v2.0.0"]
    assert not lock_file.exists()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: (unlocked) -> {newest}\n"
    assert read_pin(consumer)["commit"] == newest


def test_upgrade_reports_ref_move_when_source_has_no_pin(
    *,
    consumer: Path,
    lock_file: Path,
    publish_tags: Callable[..., dict[str, str]],
    set_ref: Callable[[str], None],
    upgrade: RunCommand,
) -> None:
    newest = publish_tags("v1.0.0", "v2.0.0")["v2.0.0"]
    set_ref("v1.0.0")
    assert not lock_file.exists()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == f"- team: v1.0.0 (unlocked) -> v2.0.0 ({newest})\n"
    assert read_pin(consumer)["ref"] == "v2.0.0"


def test_upgrade_saves_nothing_when_the_new_commit_cannot_build_a_selected_pack(
    *,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    unbuildable_pack: UnbuildablePack,
    publish_manifest: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    before = read_project_files()
    publish_manifest(unbuildable_pack.manifest)

    completed = run_pin_moving_command()

    assert completed.returncode == 2
    assert unbuildable_pack.error in completed.stderr
    assert not completed.stdout
    assert read_project_files() == before


def test_upgrade_moves_the_pin_when_the_locked_commit_cannot_build_a_pack(
    *,
    unbuildable_pin: str,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    pin_moving_arguments: list[str],
    publish_manifest: Callable[[str], str],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    before = read_project_files()
    assert f'commit = "{unbuildable_pin}"'.encode() in before[1]
    repaired = publish_manifest(REPAIRED_MANIFEST)

    completed = run_pin_moving_command()

    assert completed.returncode == 0, completed.stderr
    after = read_project_files()
    is_dry_run = "--dry-run" in pin_moving_arguments
    assert (after == before) is is_dry_run
    expected = unbuildable_pin if is_dry_run else repaired
    assert f'commit = "{expected}"'.encode() in after[1]
