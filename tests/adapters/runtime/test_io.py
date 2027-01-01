import stat
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.adapters.runtime import (
    locate_cache_root,
    move_into_place,
    prune_oldest_files,
    write_text_atomically,
)
from tests.helpers.integration import symlink_or_skip


def test_cache_root_uses_xdg_cache_home_when_absolute(cache_home: Path) -> None:
    assert locate_cache_root() == cache_home / "rulepack"


@pytest.mark.usefixtures("_set_unusable_cache_home")
def test_cache_root_defaults_to_home_when_xdg_cache_home_is_unusable(
    user_home: Path,
) -> None:
    assert locate_cache_root() == user_home / ".cache" / "rulepack"


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_atomic_write_preserves_original_when_replacement_fails(
    tmp_path: Path,
) -> None:
    target = tmp_path / "config.toml"
    target.write_bytes(b"original")
    assert target.read_bytes() == b"original"

    with pytest.raises(PermissionError, match="rename denied"):
        write_text_atomically(path=target, text="updated")

    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_atomic_write_leaves_no_file_when_creating_one_fails(tmp_path: Path) -> None:
    assert not list(tmp_path.iterdir())

    with pytest.raises(PermissionError, match="rename denied"):
        write_text_atomically(path=tmp_path / "new.toml", text="created")

    assert not list(tmp_path.iterdir())


def test_atomic_write_keeps_the_mode_when_the_target_is_read_only(
    read_only_target: Path,
) -> None:
    assert read_only_target.read_bytes() == b"original"

    write_text_atomically(path=read_only_target, text="updated")

    assert read_only_target.read_bytes() == b"updated"
    assert not read_only_target.stat().st_mode & stat.S_IWRITE


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_atomic_write_restores_read_only_mode_when_replacement_fails(
    read_only_target: Path,
) -> None:
    assert not read_only_target.stat().st_mode & stat.S_IWRITE

    with pytest.raises(PermissionError, match="rename denied"):
        write_text_atomically(path=read_only_target, text="updated")

    assert read_only_target.read_bytes() == b"original"
    assert not read_only_target.stat().st_mode & stat.S_IWRITE


@pytest.mark.usefixtures("_patch_chmod_to_fail")
def test_atomic_write_replaces_the_target_when_chmod_is_refused(
    tmp_path: Path,
) -> None:
    target = tmp_path / "shared.toml"
    target.write_bytes(b"original")
    assert target.read_bytes() == b"original"

    write_text_atomically(path=target, text="updated")

    assert target.read_bytes() == b"updated"


def test_atomic_write_applies_the_umask_when_the_file_is_new(tmp_path: Path) -> None:
    reference = tmp_path / "reference.toml"
    reference.write_bytes(b"reference")
    target = tmp_path / "new.toml"
    assert not target.exists()

    write_text_atomically(path=target, text="created")

    assert target.stat().st_mode == reference.stat().st_mode


def test_atomic_write_stays_private_when_rewriting_a_file(
    tmp_path: Path, open_spy: Mock
) -> None:
    target = tmp_path / "settings.json"
    target.write_bytes(b"original")
    open_spy.assert_not_called()

    write_text_atomically(path=target, text="updated")

    assert open_spy.call_args.args[2] == 0o600


def test_atomic_write_keeps_the_link_when_the_target_is_a_symlink(
    tmp_path: Path,
) -> None:
    real_target = tmp_path / "real.toml"
    real_target.write_bytes(b"original")
    link = tmp_path / "link.toml"
    symlink_or_skip(link=link, target=real_target)
    assert link.read_bytes() == b"original"

    write_text_atomically(path=link, text="updated")

    assert link.is_symlink()
    assert real_target.read_bytes() == b"updated"


def test_atomic_write_succeeds_when_the_symlink_loops(tmp_path: Path) -> None:
    first, second = tmp_path / "first.toml", tmp_path / "second.toml"
    symlink_or_skip(link=first, target=second)
    symlink_or_skip(link=second, target=first)
    assert not first.exists()

    write_text_atomically(path=first, text="updated")

    assert first.read_bytes() == b"updated"


def test_prune_oldest_files_keeps_newest_when_limit_exceeded(
    tmp_path: Path, aged_files: list[Path]
) -> None:
    assert sorted(tmp_path.glob("entry-*.json")) == aged_files

    prune_oldest_files(directory=tmp_path, pattern="entry-*.json", keep=2)

    assert sorted(tmp_path.glob("entry-*.json")) == aged_files[-2:]


@pytest.mark.usefixtures("_delete_file_during_stat")
def test_prune_oldest_files_prunes_the_rest_when_a_file_vanishes_midway(
    tmp_path: Path, aged_files: list[Path]
) -> None:
    assert sorted(tmp_path.glob("entry-*.json")) == aged_files

    prune_oldest_files(directory=tmp_path, pattern="entry-*.json", keep=2)

    assert sorted(tmp_path.glob("entry-*.json")) == aged_files[-2:]


def test_move_into_place_publishes_directory_when_target_is_absent(
    tmp_path: Path, pending: Path
) -> None:
    (pending / "marker.txt").write_text("ok", encoding="utf-8")
    final = tmp_path / "final"
    assert not final.exists()

    move_into_place(pending, final)

    assert not pending.exists()
    assert (final / "marker.txt").read_text(encoding="utf-8") == "ok"


@pytest.mark.usefixtures("_fail_replace_onto_existing_target")
def test_move_into_place_keeps_existing_directory_when_replace_races(
    tmp_path: Path, pending: Path
) -> None:
    (pending / "marker.txt").write_text("loser", encoding="utf-8")
    final = tmp_path / "final"
    final.mkdir()
    marker = final / "marker.txt"
    marker.write_text("winner", encoding="utf-8")
    assert marker.read_text(encoding="utf-8") == "winner"

    move_into_place(pending, final)

    assert marker.read_text(encoding="utf-8") == "winner"
