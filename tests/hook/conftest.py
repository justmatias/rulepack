import contextlib
import json
import math
import sqlite3
import subprocess
from collections.abc import Callable, Generator
from pathlib import Path
from unittest.mock import DEFAULT, Mock

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack.core.models.hook import SessionState
from rulepack.core.models.lint import Finding
from rulepack.core.ports import PackPorts, RuleEngine, WorkspaceVcs
from rulepack.core.shared import apply_deadline, normalize_file_key
from rulepack.hook.runner import HookRunner
from rulepack.hook.state import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    SESSION_LOCK_NAME,
    ReconciledFindings,
    reconcile_session_state,
)
from tests.conftest import FindingFactory
from tests.helpers import PROJECT_STORE

from .helpers import LAYOUT_CASES, LayoutCase


@register_fixture
class PrintFindingFactory(FindingFactory):
    """A single-line no-print warning on line 1, columns 1 to 9."""

    rule = "no-print"
    message = "Use logging instead of print."
    note = None


@register_fixture
class SessionStateFactory(ModelFactory[SessionState]):
    pass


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
        result = reconcile_session_state(
            state=state,
            root=tmp_path,
            findings=findings,
            scanned_files=files
            if files is not None
            else {
                normalize_file_key(finding.file, root=tmp_path) for finding in findings
            },
            min_severity="hint",
            projects=PROJECT_STORE,
        )
        state = result.finalize(omitted or [])
        return result

    return run


@pytest.fixture
def session_lock_holder(tmp_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """Another connection in the middle of writing, as a concurrent hook is."""
    with contextlib.closing(sqlite3.connect(tmp_path / SESSION_LOCK_NAME)) as holder:
        holder.execute("BEGIN IMMEDIATE")
        yield holder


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
    monkeypatch.setattr("rulepack.hook.runner.HOOK_TIMEOUT", math.inf)


@pytest.fixture
def post_edit_runner(
    *, workspace_vcs: WorkspaceVcs, pack_ports: PackPorts, rule_engine: RuleEngine
) -> HookRunner:
    return HookRunner(
        event="post-edit",
        started=0.0,
        workspace=workspace_vcs,
        packs=pack_ports,
        engine=rule_engine,
    )


@pytest.fixture
def frozen_hook_runner(
    *, workspace_vcs: WorkspaceVcs, pack_ports: PackPorts, rule_engine: RuleEngine
) -> HookRunner:
    """A post-edit runner that starts later than any real monotonic reading."""
    return HookRunner(
        event="post-edit",
        started=1e9,
        workspace=workspace_vcs,
        packs=pack_ports,
        engine=rule_engine,
    )


@pytest.fixture
def _freeze_deadline_clock(
    monkeypatch: pytest.MonkeyPatch, frozen_hook_runner: HookRunner
) -> None:
    """Stop the deadline clock at the moment the runner starts."""

    def apply_frozen_deadline(
        deadline: float, **_kwargs: object
    ) -> contextlib.AbstractContextManager[None]:
        return apply_deadline(deadline, clock=lambda: frozen_hook_runner.started)

    monkeypatch.setattr("rulepack.hook.runner.apply_deadline", apply_frozen_deadline)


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
