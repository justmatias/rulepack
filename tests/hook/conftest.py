import os
from collections.abc import Callable
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.fields import PostGenerated
from polyfactory.pytest_plugin import register_fixture

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.hook import ReconciledFindings, SessionState
from rulepack.hook.state import (
    MAX_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
)
from tests.conftest import FindingFactory


@register_fixture
class PrintFindingFactory(FindingFactory):
    """A single-line no-print warning on line 1, columns 1 to 9."""

    line = 1
    column = 1
    end_line = PostGenerated(lambda _name, values: values["line"])
    end_column = 9
    rule = "no-print"
    message = "Use logging instead of print."
    note = None


@register_fixture
class SessionStateFactory(ModelFactory[SessionState]):
    pass


@pytest.fixture
def scan_session(tmp_path: Path) -> Callable[..., ReconciledFindings]:
    state = SessionState()

    def run(
        *,
        findings: list[Finding],
        files: set[str] | None = None,
        limit: int | None = None,
    ) -> ReconciledFindings:
        nonlocal state
        result = state.reconcile(
            root=tmp_path,
            findings=findings,
            scanned_files=files,
            max_delivered=limit,
        )
        state = result.state
        return result

    return run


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
        for index in range(MAX_GROUPS_PER_FILE + 10)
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


@pytest.fixture(autouse=True)
def user_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    return home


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


@pytest.fixture(params=[("error", 1), ("warning", 2), ("info", 3), ("hint", 4)])
def severity_threshold_case(request: pytest.FixtureRequest) -> tuple[Severity, int]:
    return request.param


@pytest.fixture(
    params=[
        {"error": "write failed"},
        {"result": None},
        {"toolCall": {"name": "read_file", "args": {"Path": "sample.py"}}},
        {"toolCall": None},
        {"toolCall": {"name": "write_file", "args": {"Path": 42}}},
    ]
)
def ignored_edit(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(params=[{"hookEventName": "Stop"}, {"hookEventName": "PostInvocation"}])
def invalid_stop(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(
    params=[
        ("codex", (".codex", "hooks.json"), "{not json", "cannot read"),
        ("codex", (".codex", "hooks.json"), "[]", "expected a JSON object"),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": []}',
            "invalid 'hooks' section",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": {}}}',
            "invalid 'PostToolUse' hooks",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": ["bad"]}}',
            "invalid hook group under 'PostToolUse'",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": [{"command": "rulepack hook post-edit"}]}}',
            "expected a hook group with a 'hooks' list",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": [{"hooks": "bad"}]}}',
            "invalid 'hooks' field under 'PostToolUse'",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": [{"hooks": ["bad"]}]}}',
            "invalid hook entry under 'PostToolUse'",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            '{"hooks": {"PostToolUse": [{"hooks": [{"command": 123}]}]}}',
            "invalid hook command under 'PostToolUse'",
        ),
        (
            "codex",
            (".codex", "hooks.json"),
            (
                '{"hooks": {"PostToolUse": [{"hooks": '
                '[{"command": "rulepack hook \\"post-edit"}]}]}}'
            ),
            "ambiguous hook command",
        ),
        (
            "cursor",
            (".cursor", "hooks.json"),
            (
                '{"version": 1, "hooks": {"afterFileEdit": '
                '[{"hooks": [{"command": "rulepack hook post-edit"}]}]}}'
            ),
            "nested 'hooks' list is not supported",
        ),
    ]
)
def invalid_hook_config_case(
    request: pytest.FixtureRequest,
) -> tuple[str, tuple[str, ...], str, str]:
    case: tuple[str, tuple[str, ...], str, str] = request.param
    return case
