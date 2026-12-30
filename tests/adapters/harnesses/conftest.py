from pathlib import Path

import pytest


@pytest.fixture
def _change_to_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "current"
    directory.mkdir()
    monkeypatch.chdir(directory)
