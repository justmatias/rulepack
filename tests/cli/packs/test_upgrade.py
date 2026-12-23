import subprocess
from collections.abc import Callable

from tests.packs.helpers import UnbuildablePack

REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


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


def test_upgrade_fails_when_an_overridden_check_disappears(
    *,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    append_config: Callable[[str], None],
    publish_manifest: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    append_config('[pack_overrides]\ndisable = ["sample-error"]\n')
    before = read_project_files()
    publish_manifest("[packs.python-core]\nchecks = []\n")

    result = run_pin_moving_command()

    assert result.returncode == 2
    assert "pack_overrides: unknown checks: sample-error" in result.stderr
    assert not result.stdout
    assert read_project_files() == before
