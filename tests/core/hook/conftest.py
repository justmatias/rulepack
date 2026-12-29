import json
import math
import subprocess
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import DEFAULT, Mock

import pytest
from polyfactory.pytest_plugin import register_fixture

from rulepack.adapters.harnesses import FileHookSettingsReader
from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.hook.format import STOP_CHAR_BUDGET, FindingsFormatter
from rulepack.core.hook.history import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    FindingsReporter,
    ReconciledFindings,
    finalize_session_state,
    reconcile_session_state,
)
from rulepack.core.hook.runner import HookRunner
from rulepack.core.models.hook import (
    SessionScope,
    SessionState,
)
from rulepack.core.models.lint import Finding
from rulepack.core.ports import HookEventPorts, HookSetupPorts, LintPorts
from rulepack.core.shared import normalize_file_key
from tests.conftest import FindingFactory
from tests.helpers.integration import PROJECT_STORE

from .helpers import LAYOUT_CASES, RETRIEVAL_COMMAND, LayoutCase


@register_fixture
class PrintFindingFactory(FindingFactory):
    """A single-line no-print warning on line 1, columns 1 to 9."""

    rule = "no-print"
    message = "Use logging instead of print."
    note = None


@pytest.fixture(params=range(90, 420, 7))
def tight_budget(request: pytest.FixtureRequest) -> int:
    return int(request.param)


@pytest.fixture
def scan_session(tmp_path: Path) -> Callable[..., ReconciledFindings]:
    state = SessionState()

    def run(
        *,
        findings: list[Finding],
        files: set[str] | None = None,
        omitted: list[Finding] | None = None,
    ) -> ReconciledFindings:
        nonlocal state
        scope = SessionScope(
            session="s",
            root=tmp_path,
            scanned_files=files
            if files is not None
            else {
                normalize_file_key(finding.file, root=tmp_path) for finding in findings
            },
        )
        result = reconcile_session_state(
            state=state,
            findings=findings,
            scope=scope,
            min_severity="hint",
            read_lines=PROJECT_STORE.read_source_lines,
        )
        state = finalize_session_state(result, omitted=omitted or [])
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
        for index in range(1, MAX_DISPLAY_GROUPS_PER_FILE + 11)
    ]


@pytest.fixture
def excess_session_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(file=f"f-{index:04d}.py", line=1)
        for index in range(MAX_TRACKED_FILES + 5)
    ]


@pytest.fixture
def _commit_violating_target(
    *,
    _write_violating_target: None,
    lint_sandbox: Path,
    commit: Callable[..., None],
) -> None:
    """A violation that a working Git would report as pre-existing."""
    commit(lint_sandbox)


@pytest.fixture(params=[False, True], ids=["git-fails", "timeout"])
def _fail_changed_lines(
    *, request: pytest.FixtureRequest, _spy_on_subprocess: None, subprocess_spy: Mock
) -> None:
    """Fail or time out the changed-lines diff and leave other commands alone."""

    def fail_diff(command: list[str], **_kwargs: object) -> object:
        if "-U0" not in command:
            return DEFAULT
        if request.param:
            raise subprocess.TimeoutExpired(command, 0)
        return subprocess.CompletedProcess(command, 128, stdout=b"", stderr=b"fatal")

    subprocess_spy.side_effect = fail_diff


@pytest.fixture
def _remove_hook_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rulepack.core.hook.runner.HOOK_TIMEOUT", math.inf)


@pytest.fixture
def sqlite_state_store() -> SqliteSessionStateStore:
    return SqliteSessionStateStore()


@pytest.fixture
def hook_event_ports(
    lint_ports: LintPorts, sqlite_state_store: SqliteSessionStateStore
) -> HookEventPorts:
    return HookEventPorts(
        lint=lint_ports, state_store=sqlite_state_store, clock=time.monotonic
    )


@pytest.fixture
def findings_reporter(sqlite_state_store: SqliteSessionStateStore) -> FindingsReporter:
    return FindingsReporter(
        state_store=sqlite_state_store,
        clock=time.monotonic,
        min_severity="hint",
        deadline=math.inf,
        formatter=FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET, retrieval_command=RETRIEVAL_COMMAND
        ),
    )


@pytest.fixture
def post_edit_runner(hook_event_ports: HookEventPorts) -> HookRunner:
    return HookRunner(event="post-edit", started=0.0, ports=hook_event_ports)


@pytest.fixture
def frozen_hook_runner(hook_event_ports: HookEventPorts) -> HookRunner:
    """A post-edit runner that starts later than any real monotonic reading, on a
    clock stopped at that moment.
    """
    started = 1e9
    ports = replace(hook_event_ports, clock=lambda: started)
    return HookRunner(event="post-edit", started=started, ports=ports)


@pytest.fixture(params=list(LAYOUT_CASES.values()), ids=list(LAYOUT_CASES))
def layout_case(request: pytest.FixtureRequest) -> LayoutCase:
    return request.param


@pytest.fixture
def _write_broken_nested_config(lint_sandbox: Path) -> None:
    """A project nested in the sandbox, with a config that fails to load."""
    nested = lint_sandbox / "nested"
    nested.mkdir()
    (nested / "clean.py").write_text("value = 1\n", encoding="utf-8")
    (nested / ".rulepack.toml").write_text(
        "[scan]\nnot_a_setting = true\n", encoding="utf-8"
    )


@pytest.fixture
def two_project_payload(lint_sandbox: Path) -> str:
    """A patch to the sandbox project, then to the project nested in it."""
    patch = "*** Update File: target.py\n*** Update File: nested/clean.py\n"
    return json.dumps({
        "cwd": str(lint_sandbox),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    })


@pytest.fixture
def _write_stop_hook_settings(tmp_path: Path) -> None:
    """Claude Code settings that register only the stop hook."""
    settings = tmp_path / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text(
        '{"hooks": {"Stop": [{"command": "rulepack hook stop"}]}}', encoding="utf-8"
    )


@pytest.fixture
def hook_setup_ports() -> HookSetupPorts:
    """A machine without rulepack on its PATH."""
    return HookSetupPorts(
        projects=PROJECT_STORE,
        hook_files=FileHookSettingsReader(),
        is_executable_available=lambda _: False,
    )
