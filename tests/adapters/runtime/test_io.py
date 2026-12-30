from pathlib import Path

import pytest

from rulepack.adapters.runtime import (
    locate_cache_root,
    move_into_place,
    prune_oldest_files,
    write_text_atomically,
)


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
    assert pending.is_dir()
    assert (pending / "marker.txt").read_text(encoding="utf-8") == "loser"
    assert marker.read_text(encoding="utf-8") == "winner"

    move_into_place(pending, final)

    assert pending.exists()
    assert (pending / "marker.txt").read_text(encoding="utf-8") == "loser"
    assert marker.read_text(encoding="utf-8") == "winner"
