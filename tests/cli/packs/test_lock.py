import subprocess
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from rulepack.cli.packs import main
from tests import read_head_commit
from tests.packs.helpers import clear_selection


def test_lock_pins_the_branch_head_when_a_git_source_is_declared(
    lock_text: str, source_work: Path
) -> None:
    assert f'commit = "{read_head_commit(source_work)}"' in lock_text
    assert 'ref = "main"' in lock_text


def test_lock_leaves_the_file_unchanged_when_run_twice(
    *,
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


@pytest.mark.usefixtures("_push_new_source_commit")
def test_lock_keeps_the_pin_when_the_branch_moves(
    *,
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


def test_lock_writes_lf_line_endings_when_run_on_any_platform(
    locked_consumer: Path,
) -> None:
    assert b"\r" not in (locked_consumer / "rulepack.lock").read_bytes()


def test_lock_cleans_staging_when_clone_fails(
    *,
    consumer: Path,
    cache_directory: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    missing = (tmp_path / "missing.git").as_uri()
    (consumer / ".rulepack.toml").write_text(
        f'[sources.team]\ngit = "{missing}"\nref = "main"\n', encoding="utf-8"
    )

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 2
    assert not list(cache_directory.glob("*/clone-*"))


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_previewing_pack_changes(
    *,
    pack_change_command: str,
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
) -> None:
    assert main([pack_change_command, "--dry-run"], start=consumer) == 0
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_locking_sources(
    *,
    lock_command: list[str],
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
) -> None:
    assert "[sources.team]" not in lock_file.read_bytes().decode()

    assert main(lock_command, start=consumer) == 0
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]
    assert "[sources.team]" in lock_file.read_bytes().decode()


def test_add_preserves_files_when_packs_share_a_check(
    *,
    colliding_references: list[str],
    locked_consumer: Path,
    source_url: str,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    if "team/python-core" in colliding_references:
        clear_selection(locked_consumer)
    before = read_project_files()

    result = run_rulepack(
        "packs",
        "add",
        *colliding_references,
        "--source",
        f"other={source_url}@main",
        working_directory=locked_consumer,
    )

    assert result.returncode == 2
    assert (
        "check 'sample-error' is in pack 'team/python-core' and in pack 'other/python-core'"
        in result.stderr
    )
    assert read_project_files() == before


def test_remove_preserves_files_when_an_override_needs_the_pack(
    *,
    locked_consumer: Path,
    append_config: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    append_config('[pack_overrides.severity]\nsample-error = "warning"\n')
    before = read_project_files()

    result = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=locked_consumer
    )

    assert result.returncode == 2
    assert "pack_overrides: unknown checks: sample-error" in result.stderr
    assert read_project_files() == before


def test_lock_preserves_files_when_a_new_source_duplicates_a_check(
    *,
    locked_consumer: Path,
    source_url: str,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text().replace(
            '"team/python-core"', '"team/python-core", "other/python-core"'
        )
        + f'\n[sources.other]\ngit = "{source_url}"\nref = "main"\n',
        encoding="utf-8",
    )
    before = read_project_files()

    result = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert result.returncode == 2
    assert "check 'sample-error' is in pack" in result.stderr
    assert read_project_files() == before


@pytest.mark.usefixtures("_trace_git_after_advancing_aliases")
def test_lock_skips_the_refresh_when_every_pin_matches_its_ref(
    *,
    consumer: Path,
    git_trace: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    before = read_project_files()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    assert read_project_files() == before
    assert "git fetch --quiet --prune" not in git_trace.read_text(encoding="utf-8")
