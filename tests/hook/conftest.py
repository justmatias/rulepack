from pathlib import Path

import pytest

from rulepack.config import Severity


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


@pytest.fixture(
    params=[
        ("error", "error", True),
        ("warning", "error", False),
        ("info", "error", False),
        ("hint", "error", False),
        ("error", "warning", True),
        ("warning", "warning", True),
        ("info", "warning", False),
        ("hint", "warning", False),
        ("Warning", "warning", True),
        ("info", "info", True),
        ("hint", "info", False),
        ("hint", "hint", True),
        (None, "error", True),
        ("unknown", "error", True),
    ]
)
def severity_threshold_case(
    request: pytest.FixtureRequest,
) -> tuple[str | None, Severity, bool]:
    case: tuple[str | None, Severity, bool] = request.param
    return case
