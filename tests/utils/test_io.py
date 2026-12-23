from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.utils import move_into_place, write_text_atomically


def test_atomic_write_preserves_original_when_replacement_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "config.toml"
    target.write_bytes(b"original")
    assert target.read_bytes() == b"original"
    monkeypatch.setattr(Path, "replace", Mock(side_effect=PermissionError("denied")))

    with pytest.raises(PermissionError, match="denied"):
        write_text_atomically(path=target, text="updated")

    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]


def test_move_into_place_publishes_directory_when_target_is_absent(
    tmp_path: Path, pending: Path
) -> None:
    (pending / "marker.txt").write_text("ok", encoding="utf-8")
    final = tmp_path / "final"
    assert not final.exists()

    move_into_place(pending, final)

    assert not pending.exists()
    assert (final / "marker.txt").read_text(encoding="utf-8") == "ok"


def test_move_into_place_keeps_existing_directory_when_replace_races(
    *, tmp_path: Path, pending: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (pending / "marker.txt").write_text("loser", encoding="utf-8")
    final = tmp_path / "final"
    final.mkdir()
    marker = final / "marker.txt"
    marker.write_text("winner", encoding="utf-8")
    assert marker.read_text(encoding="utf-8") == "winner"
    monkeypatch.setattr(Path, "replace", Mock(side_effect=OSError("already exists")))

    move_into_place(pending, final)

    assert marker.read_text(encoding="utf-8") == "winner"
