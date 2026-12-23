from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.utils import write_text_atomically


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
