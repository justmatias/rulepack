from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tests.e2e.helpers import CliProject
from tests.helpers.integration import PROJECT_STORE

from .helpers import PackProject, PackSource


def test_lock_pins_the_branch_head_when_a_git_source_is_declared(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    lock_text = locked_project.read_text("rulepack.lock")

    assert f'commit = "{pack_source.head}"' in lock_text
    assert 'ref = "main"' in lock_text


def test_lock_keeps_the_pin_when_the_branch_moves(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    before = locked_project.read_text("rulepack.lock")
    pack_source.publish_file("notes.md", "# Notes\n")

    completed = locked_project.run("packs", "lock")

    assert completed.returncode == 0, completed.stderr
    assert locked_project.read_text("rulepack.lock") == before


def test_lock_cleans_staging_when_clone_fails(
    *, consumer_project: PackProject, cache_directory: Path, tmp_path: Path
) -> None:
    missing = (tmp_path / "missing.git").as_uri()
    consumer_project.write_text(
        ".rulepack.toml",
        f'[sources.team]\ngit = "{missing}"\nref = "main"\n',
    )

    completed = consumer_project.run("packs", "lock")

    assert completed.returncode == 2
    assert not list(cache_directory.glob("*/clone-*"))


def test_lock_records_no_source_when_the_only_source_is_a_path(
    path_project: CliProject,
) -> None:
    completed = path_project.run("packs", "lock")

    assert completed.returncode == 0, completed.stderr
    assert PROJECT_STORE.read_lock(path_project.root / "rulepack.lock").sources == {}


@pytest.mark.usefixtures("_install_read_text_spy")
def test_reads_lock_once_when_previewing_pack_changes(
    consumer_project: PackProject, read_text_spy: MagicMock
) -> None:
    lock_file = consumer_project.write_text("rulepack.lock", "[sources]\n")

    completed = consumer_project.run("packs", "upgrade", "--dry-run")

    assert completed.returncode == 0, completed.stderr
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]


@pytest.mark.usefixtures("_install_read_text_spy")
def test_reads_lock_once_when_locking_sources(
    consumer_project: PackProject, read_text_spy: MagicMock
) -> None:
    lock_file = consumer_project.write_text("rulepack.lock", "[sources]\n")
    assert "[sources.team]" not in lock_file.read_bytes().decode()

    completed = consumer_project.run("packs", "lock")

    assert completed.returncode == 0, completed.stderr
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]
    assert "[sources.team]" in lock_file.read_bytes().decode()


def test_lock_preserves_files_when_a_new_source_duplicates_a_check(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    locked_project.replace_text(
        relative=".rulepack.toml",
        old='"team/python-core"',
        new='"team/python-core", "other/python-core"',
    )
    locked_project.append_git_sources(url=pack_source.url, refs={"other": "main"})
    before = locked_project.read_files(".rulepack.toml", "rulepack.lock")

    result = locked_project.run("packs", "lock")

    assert result.returncode == 2
    assert "check 'sample-error' is in pack" in result.stderr
    assert locked_project.read_files(".rulepack.toml", "rulepack.lock") == before


@pytest.mark.usefixtures("_trace_git")
def test_lock_skips_the_refresh_when_every_pin_matches_its_ref(
    *,
    consumer_project: PackProject,
    pack_source: PackSource,
    git_trace: Path,
) -> None:
    pack_source.push_branch("topic")
    consumer_project.append_git_sources(
        url=pack_source.url, refs={"alias": "main", "topic": "topic"}
    )
    consumer_project.lock_at_ref("main")
    pack_source.publish_file("notes.md", "# Notes\n")
    before = consumer_project.read_files(".rulepack.toml", "rulepack.lock")
    git_trace.write_text("", encoding="utf-8")

    completed = consumer_project.run("packs", "lock")

    assert completed.returncode == 0, completed.stderr
    assert consumer_project.read_files(".rulepack.toml", "rulepack.lock") == before
    assert "git fetch --quiet --prune" not in git_trace.read_text(encoding="utf-8")
