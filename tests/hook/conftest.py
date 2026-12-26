import json
import math
import os
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.fields import PostGenerated
from polyfactory.pytest_plugin import register_fixture

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.hook.runner import HookRunner
from rulepack.hook.state import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
    ReconciledFindings,
    SessionState,
)
from rulepack.utils import apply_deadline, normalize_file_key
from tests.conftest import FindingFactory

from .helpers import LAYOUT_CASES, LayoutCase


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
        result = state.reconcile(
            root=tmp_path,
            findings=findings,
            scanned_files=files
            if files is not None
            else {
                normalize_file_key(finding.file or "", root=tmp_path)
                for finding in findings
            },
            min_severity="hint",
        )
        state = result.finalize(omitted or [])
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
        for index in range(MAX_DISPLAY_GROUPS_PER_FILE + 10)
    ]


@pytest.fixture
def excess_session_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(file=f"f-{index:04d}.py", line=1)
        for index in range(MAX_TRACKED_FILES + 5)
    ]


@pytest.fixture(params=[math.inf, 0], ids=["git-fails", "timeout"])
def git_failure_deadline(request: pytest.FixtureRequest) -> float:
    """A deadline that lets Git fail on its own, or one that has already passed."""
    return float(request.param)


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
def _keep_two_state_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rulepack.hook.state.MAX_STATE_FILES", 2)


@pytest.fixture(params=[("error", 1), ("warning", 2), ("info", 3), ("hint", 4)])
def severity_threshold_case(request: pytest.FixtureRequest) -> tuple[Severity, int]:
    return request.param


@pytest.fixture
def _remove_hook_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rulepack.hook.runner.HOOK_TIMEOUT", math.inf)


@pytest.fixture
def post_edit_runner() -> HookRunner:
    return HookRunner(event="post-edit", started=0.0)


@pytest.fixture
def frozen_hook_runner() -> HookRunner:
    """A post-edit runner that starts later than any real monotonic reading."""
    return HookRunner(event="post-edit", started=1e9)


@pytest.fixture
def _freeze_deadline_clock(
    monkeypatch: pytest.MonkeyPatch, frozen_hook_runner: HookRunner
) -> None:
    """Stop the deadline clock at the moment the runner starts."""
    monkeypatch.setattr(
        "rulepack.hook.runner.apply_deadline",
        partial(apply_deadline, clock=lambda: frozen_hook_runner.started),
    )


@pytest.fixture
def linked_settings(tmp_path: Path) -> Path:
    return tmp_path / "settings.json"


@pytest.fixture
def settings_target(tmp_path: Path) -> Path:
    return tmp_path / "dotfiles.json"


@pytest.fixture
def _link_settings_file(linked_settings: Path, settings_target: Path) -> None:
    settings_target.write_text("{}", encoding="utf-8")
    try:
        linked_settings.symlink_to(settings_target)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture(params=list(LAYOUT_CASES.values()), ids=list(LAYOUT_CASES))
def layout_case(request: pytest.FixtureRequest) -> LayoutCase:
    return request.param


@pytest.fixture(
    params=[
        ("rulepack hook stop", False),
        ("rulepack hook stop\n", False),
        ("rulepack hook stop 2>&1", False),
        ("rulepack hook stop &>log >|other <&0", False),
        ("rulepack hook stop --note 'a; b' \"c && d\" e\\;f", False),
        ("format && rulepack hook stop", True),
        ("rulepack hook stop || true", True),
        ("rulepack hook stop; notify", True),
        ("rulepack hook stop | tee log", True),
        ("rulepack hook stop |& tee log", True),
        ("rulepack hook stop &", True),
        ("rulepack hook stop\nnotify", True),
    ]
)
def chain_case(request: pytest.FixtureRequest) -> tuple[str, bool]:
    """A command and whether it runs more than one."""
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
