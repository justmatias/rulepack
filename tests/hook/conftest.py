from pathlib import Path

import pytest


@pytest.fixture
def current_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "current"
    directory.mkdir()
    monkeypatch.chdir(directory)
    return Path.cwd()


@pytest.fixture(
    params=[
        {},
        {"stop_hook_active": False},
        {"loop_count": 0},
        {"stop_hook_active": False, "loop_count": 0},
    ]
)
def non_continuation_payload(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(
    params=[
        {"stop_hook_active": True},
        {"loop_count": 1},
        {"stop_hook_active": False, "loop_count": 2},
    ]
)
def continuation_payload(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param
