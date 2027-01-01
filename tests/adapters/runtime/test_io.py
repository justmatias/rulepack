import os
import stat
from pathlib import Path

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


def test_atomic_write_skips_rewrite_when_content_is_unchanged(tmp_path: Path) -> None:
    target = tmp_path / "same.toml"
    target.write_bytes(b"same")

    write_text_atomically(path=target, text="same")

    assert target.read_bytes() == b"same"


def test_atomic_write_replaces_read_only_target_and_preserves_mode(
    tmp_path: Path,
) -> None:
    target = tmp_path / "readonly.toml"
    target.write_bytes(b"original")
    target.chmod(stat.S_IREAD)
    try:
        write_text_atomically(path=target, text="updated")

        assert target.read_bytes() == b"updated"
        assert not (target.stat().st_mode & stat.S_IWRITE)
        assert list(tmp_path.iterdir()) == [target]
    finally:
        target.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_atomic_write_restores_read_only_mode_when_replacement_fails(
    tmp_path: Path,
) -> None:
    target = tmp_path / "readonly.toml"
    target.write_bytes(b"original")
    target.chmod(stat.S_IREAD)
    try:
        with pytest.raises(PermissionError, match="rename denied"):
            write_text_atomically(path=target, text="updated")

        assert target.read_bytes() == b"original"
        assert not (target.stat().st_mode & stat.S_IWRITE)
        assert list(tmp_path.iterdir()) == [target]
    finally:
        target.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_atomic_write_creates_new_file_with_umask_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_modes: list[int] = []
    real_open = os.open

    def record_open(
        path: str | bytes | os.PathLike[str], flags: int, mode: int = 0o777
    ) -> int:
        seen_modes.append(mode)
        return real_open(path, flags, mode)

    monkeypatch.setattr(os, "open", record_open)
    target = tmp_path / "new.toml"
    reference = tmp_path / "reference.toml"
    reference.write_text("ref", encoding="utf-8")

    write_text_atomically(path=target, text="created")

    assert target.read_bytes() == b"created"
    assert seen_modes == [0o666]
    assert (target.stat().st_mode & 0o777) == (reference.stat().st_mode & 0o777)


def test_atomic_write_writes_to_resolved_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_target = tmp_path / "real.toml"
    real_target.write_text("original", encoding="utf-8")
    alias = tmp_path / "alias.toml"
    real_resolve = Path.resolve

    def resolve_alias(self: Path, strict: bool = False) -> Path:
        if self == alias:
            return real_target
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_alias)

    write_text_atomically(path=alias, text="updated")

    assert real_target.read_bytes() == b"updated"
    assert not alias.exists()


def test_atomic_write_updates_symlink_target_and_keeps_link(tmp_path: Path) -> None:
    real_target = tmp_path / "real.toml"
    real_target.write_text("original", encoding="utf-8")
    link = tmp_path / "link.toml"
    symlink_or_skip(link=link, target=real_target)

    write_text_atomically(path=link, text="updated")

    assert link.is_symlink()
    assert real_target.read_bytes() == b"updated"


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
