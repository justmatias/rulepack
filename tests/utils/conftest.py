from pathlib import Path

import pytest


@pytest.fixture
def pending(tmp_path: Path) -> Path:
    directory = tmp_path / "pending"
    directory.mkdir()
    return directory


@pytest.fixture(params=[False, True], ids=["pipes", "files"])
def output_to_files(request: pytest.FixtureRequest) -> bool:
    return request.param
