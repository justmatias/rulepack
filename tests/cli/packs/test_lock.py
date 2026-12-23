import subprocess
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from rulepack.packs import read_lock
from tests.helpers import read_head_commit


def test_lock_pins_the_branch_head_when_a_git_source_is_declared(
    lock_text: str, source_work: Path
) -> None:
    assert f'commit = "{read_head_commit(source_work)}"' in lock_text
    assert 'ref = "main"' in lock_text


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


def test_lock_records_no_source_when_the_only_source_is_a_path(
    *,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert read_lock(path_consumer / "rulepack.lock").sources == {}


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_previewing_pack_changes(
    *,
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "packs", "upgrade", "--dry-run", working_directory=consumer
    )

    assert completed.returncode == 0, completed.stderr
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_locking_sources(
    *,
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert "[sources.team]" not in lock_file.read_bytes().decode()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]
    assert "[sources.team]" in lock_file.read_bytes().decode()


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


def test_packs_lock_fails_with_timeout_error_when_git_stalls(
    *,
    consumer: Path,
    lock_file: Path,
    source_url: str,
    install_stalled_git: Callable[[], list[float]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert not lock_file.exists()
    timeouts = install_stalled_git()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 2
    assert "git clone" in completed.stderr
    assert source_url in completed.stderr
    assert "timed out" in completed.stderr
    assert timeouts[0] == pytest.approx(0.05)
    assert not lock_file.exists()
