import math
import os
import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.fields import PostGenerated
from polyfactory.pytest_plugin import register_fixture

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.hook import HookRunner
from rulepack.hook.attribution import ChangedLines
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


@pytest.fixture
def tracked_file(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    """Commit tracked.py with three single-line assignments."""
    tracked = fresh_repository / "tracked.py"
    tracked.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    commit(fresh_repository, "tracked")
    return tracked


@pytest.fixture
def ignored_file(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    """Write scratch/notes.py under a committed `.gitignore` entry for scratch/."""
    (fresh_repository / ".gitignore").write_text("scratch/\n", encoding="utf-8")
    commit(fresh_repository, "ignore scratch")
    ignored = fresh_repository / "scratch" / "notes.py"
    ignored.parent.mkdir()
    ignored.write_text("x = 1\n", encoding="utf-8")
    return ignored


@pytest.fixture
def changed_lines() -> ChangedLines:
    return ChangedLines(
        available=True,
        untracked={"new.py"},
        ranges={"edited.py": [(10, 12)]},
    )


@pytest.fixture(
    params=[
        {"file": "new.py", "line": 5},
        {"file": "edited.py", "line": 9, "end_line": 10},
    ],
    ids=["untracked", "overlapping"],
)
def attributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)


@pytest.fixture(
    params=[
        {"file": "edited.py", "line": 1, "end_line": 5},
        {"file": "other.py", "line": 1},
    ],
    ids=["untouched-lines", "unchanged-file"],
)
def unattributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)


@pytest.fixture(
    params=[0, 1, 2, 3],
    ids=["diff", "ls-files", "later-diff", "later-ls-files"],
)
def _fail_git_command(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Make the n-th git call, counted from zero, exit with status 1."""
    succeeded = [subprocess.CompletedProcess(["git"], 0, b"", b"")] * request.param
    calls = iter([*succeeded, subprocess.CompletedProcess(["git"], 1, b"", b"err")])

    def return_next_result(
        *_args: object, **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        return next(calls)

    monkeypatch.setattr(subprocess, "run", return_next_result)


@pytest.fixture
def git_process() -> Mock:
    """A git whose first call succeeds and whose second one times out."""
    return Mock(
        side_effect=[
            subprocess.CompletedProcess(["git"], 0, b"", b""),
            subprocess.TimeoutExpired(["git"], 0),
        ]
    )


@pytest.fixture
def _stub_git_process(monkeypatch: pytest.MonkeyPatch, git_process: Mock) -> None:
    monkeypatch.setattr(subprocess, "run", git_process)


@pytest.fixture
def ticking_clock() -> Callable[[], float]:
    """A monotonic clock that reads 100 seconds, then 101."""
    return iter((100.0, 101.0)).__next__


@pytest.fixture
def subprocess_spy() -> Mock:
    return Mock(wraps=subprocess.run)


@pytest.fixture
def _spy_on_subprocess(monkeypatch: pytest.MonkeyPatch, subprocess_spy: Mock) -> None:
    monkeypatch.setattr(subprocess, "run", subprocess_spy)


@pytest.fixture
def _time_out_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every git call exceed its timeout."""

    def raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(["git"], 0.1)

    monkeypatch.setattr(subprocess, "run", raise_timeout)


@pytest.fixture
def _shrink_argv_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fit one short path in each git command."""
    monkeypatch.setattr("rulepack.utils.argv.ARGV_CHAR_BUDGET", 20)


@pytest.fixture
def git_process_past_its_deadline() -> Mock:
    """A git that succeeds until it is started with no time left."""

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        if kwargs["timeout"] == 0:
            raise subprocess.TimeoutExpired(command, 0)
        return subprocess.CompletedProcess(command, 0, b"", b"")

    return Mock(side_effect=run)


@pytest.fixture
def _stub_git_process_past_its_deadline(
    monkeypatch: pytest.MonkeyPatch, git_process_past_its_deadline: Mock
) -> None:
    monkeypatch.setattr(subprocess, "run", git_process_past_its_deadline)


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
