import os
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.hook import SessionState
from rulepack.hook.state import (
    MAX_FINDINGS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
)
from tests.conftest import FindingFactory


@register_fixture
class SessionStateFactory(ModelFactory[SessionState]):
    pass


@pytest.fixture
def scanned_service_file() -> set[str]:
    return {"src/service.py"}


@pytest.fixture
def three_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(line=1, rule="rule-a", message="A"),
        finding_factory.build(line=2, rule="rule-b", message="B"),
        finding_factory.build(line=3, rule="rule-c", message="C"),
    ]


@pytest.fixture
def base_finding(finding_factory: type[FindingFactory]) -> Finding:
    return finding_factory.build(line=1)


@pytest.fixture
def two_file_findings(
    finding_factory: type[FindingFactory],
) -> tuple[Finding, Finding]:
    return (
        finding_factory.build(file="a.py", rule="rule-a", message="A"),
        finding_factory.build(file="b.py", rule="rule-b", message="B"),
    )


@pytest.fixture
def excess_file_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(file="big.py", line=index, rule=f"r-{index:04d}")
        for index in range(MAX_FINDINGS_PER_FILE + 10)
    ]


@pytest.fixture
def excess_session_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(file=f"f-{index:04d}.py", line=1)
        for index in range(MAX_TRACKED_FILES + 5)
    ]


@pytest.fixture
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


@pytest.fixture
def stale_state_files(tmp_path: Path) -> list[Path]:
    created: list[Path] = []
    for index in range(5):
        candidate = tmp_path / f"{STATE_FILE_PREFIX}{index}.json"
        candidate.write_text("{}", encoding="utf-8")
        os.utime(candidate, (1000 + index, 1000 + index))
        created.append(candidate)
    return created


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
