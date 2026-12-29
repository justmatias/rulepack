import json
import math
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from unittest.mock import DEFAULT, Mock

import pytest
from polyfactory.pytest_plugin import register_fixture

from rulepack.adapters.harnesses import FileHookSettingsReader
from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.core.hook import diagnose_hooks, plan_install, plan_uninstall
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
    CLAUDE_SETUP,
    HARNESS_SETUPS,
    BlockedPlan,
    DoctorCheck,
    HarnessSetup,
    HookEvent,
    SessionScope,
    SessionState,
    SettingsPlan,
    TrackedScan,
)
from rulepack.core.models.lint import Finding, judge_findings
from rulepack.core.ports import HookEventPorts, HookSetupPorts, LintPorts
from rulepack.core.shared import Severity, normalize_file_key
from tests.conftest import FindingFactory
from tests.helpers.integration import PROJECT_STORE, run_git
from tests.helpers.pure import (
    DOCUMENTED_HOOK_FILES,
    HookFileCase,
    make_claude_hooks,
    remove_hook_event,
)

from .helpers import (
    BROKEN_CLAUDE_HOOKS,
    COVERAGE_CASES,
    INSTALL_CASES,
    LAYOUT_CASES,
    POST_EDIT_UNDER_STOP,
    REMOVAL_CASES,
    RETRIEVAL_COMMAND,
    BrokenHookCase,
    CoverageCase,
    FileState,
    LayoutCase,
    OtherScope,
    PostEditUnderStopCase,
    RemovalCase,
    make_file_state,
    render,
)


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
        "session_id": "two-projects",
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


@pytest.fixture
def installed_setup_ports(hook_setup_ports: HookSetupPorts) -> HookSetupPorts:
    """A machine that has every program but `missing-tool`."""
    return replace(
        hook_setup_ports,
        is_executable_available=lambda name: name != "missing-tool",
    )


@pytest.fixture
def diagnose(
    *, git_repository: Path, user_home: Path, installed_setup_ports: HookSetupPorts
) -> Callable[[], list[DoctorCheck]]:
    return partial(
        diagnose_hooks,
        directory=git_repository,
        home=user_home,
        ports=installed_setup_ports,
    )


@pytest.fixture
def _write_empty_config(write_config: Callable[..., Path]) -> None:
    write_config("")


@pytest.fixture
def claude_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.json"


@pytest.fixture
def claude_local_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.local.json"


@pytest.fixture(
    params=list(DOCUMENTED_HOOK_FILES.values()), ids=list(DOCUMENTED_HOOK_FILES)
)
def documented_case(request: pytest.FixtureRequest) -> HookFileCase:
    return request.param


@pytest.fixture(params=[b"", b"\xef\xbb\xbf"], ids=["utf8", "utf8-bom"])
def documented_hook_file(
    *,
    request: pytest.FixtureRequest,
    documented_case: HookFileCase,
    git_repository: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> HookFileCase:
    """Write the documented setup, with or without a byte order mark."""
    base = user_home if documented_case.in_home else git_repository
    path = base / documented_case.path
    write_hook_file(path, documented_case.document)
    path.write_bytes(request.param + path.read_bytes())
    return documented_case


@pytest.fixture(params=list(COVERAGE_CASES.values()), ids=list(COVERAGE_CASES))
def coverage_case(request: pytest.FixtureRequest) -> CoverageCase:
    return request.param


@pytest.fixture
def _write_project_and_user_hooks(
    *,
    coverage_case: CoverageCase,
    git_repository: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(git_repository / coverage_case.project_path, coverage_case.document)
    write_hook_file(user_home / coverage_case.user_path, coverage_case.document)


@pytest.fixture(params=["post-edit", "stop"])
def missing_event_line(
    *,
    request: pytest.FixtureRequest,
    coverage_case: CoverageCase,
    git_repository: Path,
    write_hook_file: Callable[[Path, object], None],
) -> str:
    """Register only one rulepack event; return what doctor says of the other."""
    harness_event = (
        coverage_case.stop_event
        if request.param == "stop"
        else coverage_case.post_edit_event
    )
    write_hook_file(
        git_repository / coverage_case.project_path,
        remove_hook_event(coverage_case.document, harness_event),
    )
    return (
        f"`rulepack hook {request.param}` is not registered."
        f" Add it under {harness_event}"
    )


@pytest.fixture(
    params=list(POST_EDIT_UNDER_STOP.values()), ids=list(POST_EDIT_UNDER_STOP)
)
def post_edit_under_stop(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> PostEditUnderStopCase:
    case: PostEditUnderStopCase = request.param
    handlers = [
        {"type": "command", "command": command}
        for command in (case.command, "rulepack hook stop")
    ]
    write_hook_file(claude_settings_path, {"hooks": {"Stop": [{"hooks": handlers}]}})
    return case


@pytest.fixture(
    params=list(BROKEN_CLAUDE_HOOKS.values()), ids=list(BROKEN_CLAUDE_HOOKS)
)
def broken_hooks_failure(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> str:
    """Write one broken Claude Code setup; return how doctor's failure reads."""
    case: BrokenHookCase = request.param
    write_hook_file(claude_settings_path, case.document)
    return f"fail Claude Code .claude/settings.json{case.failure}"


@pytest.fixture
def _write_claude_hooks(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks())


@pytest.fixture
def plan_for_install(
    *, git_repository: Path, user_home: Path, hook_setup_ports: HookSetupPorts
) -> Callable[..., SettingsPlan | BlockedPlan]:
    def plan(
        *,
        harness: HarnessSetup = CLAUDE_SETUP,
        user_scope: bool = False,
        home: Path | None = None,
    ) -> SettingsPlan | BlockedPlan:
        return plan_install(
            harness=harness,
            user_scope=user_scope,
            directory=git_repository,
            home=home or user_home,
            ports=hook_setup_ports,
        )

    return plan


@pytest.fixture
def plan_for_uninstall(
    *, git_repository: Path, user_home: Path, hook_setup_ports: HookSetupPorts
) -> Callable[..., SettingsPlan | BlockedPlan]:
    def plan(
        *,
        harness: HarnessSetup = CLAUDE_SETUP,
        user_scope: bool = False,
        home: Path | None = None,
    ) -> SettingsPlan | BlockedPlan:
        return plan_uninstall(
            harness=harness,
            user_scope=user_scope,
            directory=git_repository,
            home=home or user_home,
            ports=hook_setup_ports,
        )

    return plan


@pytest.fixture(params=HARNESS_SETUPS, ids=lambda setup: setup.slug)
def harness_setup(request: pytest.FixtureRequest) -> HarnessSetup:
    return request.param


@pytest.fixture(params=[False, True], ids=["project", "user"])
def user_scope(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.fixture
def settings_path(
    *,
    harness_setup: HarnessSetup,
    user_scope: bool,
    git_repository: Path,
    user_home: Path,
) -> Path:
    case = INSTALL_CASES[harness_setup.slug]
    if user_scope:
        return user_home / case.user_path
    return git_repository / case.project_path


@pytest.fixture(params=["missing", "blank", "empty object", "populated", "installed"])
def file_state(
    *,
    request: pytest.FixtureRequest,
    harness_setup: HarnessSetup,
    settings_path: Path,
) -> FileState:
    state = make_file_state(case=INSTALL_CASES[harness_setup.slug], state=request.param)
    if state.before is not None:
        settings_path.parent.mkdir(parents=True)
        settings_path.write_bytes(state.before.encode())
    return state


@pytest.fixture(params=["", "﻿"], ids=["utf8", "utf8-bom"])
def populated_text(
    *,
    request: pytest.FixtureRequest,
    harness_setup: HarnessSetup,
    settings_path: Path,
) -> str:
    """Write the harness's settings without rulepack; return the text written."""
    case = INSTALL_CASES[harness_setup.slug]
    text = f"{request.param}{render(case.populated, indent=4)}"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_bytes(text.encode())
    return text


@pytest.fixture(
    params=[
        "{not json",
        "[]",
        '{"hooks": []}',
        '{"hooks": {"Stop": {}}}',
        '// comment\n{"hooks": {}}',
    ],
    ids=["syntax", "not an object", "hooks list", "event object", "comment"],
)
def _write_broken_settings(
    request: pytest.FixtureRequest, claude_settings_path: Path
) -> None:
    claude_settings_path.parent.mkdir(parents=True)
    claude_settings_path.write_bytes(request.param.encode())


@pytest.fixture(params=["{not json", None], ids=["syntax", "directory"])
def _write_broken_local_settings(
    *,
    request: pytest.FixtureRequest,
    claude_local_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    if request.param is None:
        claude_local_settings_path.mkdir(parents=True)
    else:
        write_hook_file(claude_local_settings_path, request.param)


@pytest.fixture(params=[b"", b"\xef\xbb\xbf \r\n"], ids=["empty", "bom-whitespace"])
def _write_blank_local_settings(
    request: pytest.FixtureRequest, claude_local_settings_path: Path
) -> None:
    claude_local_settings_path.parent.mkdir(parents=True)
    claude_local_settings_path.write_bytes(request.param)


@pytest.fixture(params=list(REMOVAL_CASES.values()), ids=list(REMOVAL_CASES))
def removal_case(
    request: pytest.FixtureRequest, claude_settings_path: Path
) -> RemovalCase:
    """Write the case's Claude Code settings; return the case."""
    case: RemovalCase = request.param
    claude_settings_path.parent.mkdir(parents=True)
    claude_settings_path.write_bytes(render(case.before).encode())
    return case


@pytest.fixture(params=[False, True], ids=["project", "user"])
def other_scope(
    *,
    request: pytest.FixtureRequest,
    git_repository: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> OtherScope:
    """Register the hooks in one scope; describe how the other scope sees them."""
    user_holds_hooks: bool = request.param
    base = user_home if user_holds_hooks else git_repository
    write_hook_file(base / ".claude" / "settings.json", make_claude_hooks())
    shown = "~/.claude/settings.json" if user_holds_hooks else ".claude/settings.json"
    return OtherScope(changed_user_scope=not user_holds_hooks, shown=shown)


@pytest.fixture(
    params=["no-config", "nested-repository", "outside-workspace", "excluded"]
)
def unscannable_edit(
    *,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    lint_sandbox: Path,
    bare_except_source: str,
) -> Path:
    """An edited violation that no project's hook scans."""
    if request.param == "nested-repository":
        (lint_sandbox / "nested").mkdir()
        run_git(lint_sandbox / "nested", "init", "--quiet")
        target = lint_sandbox / "nested" / "target.py"
    elif request.param == "outside-workspace":
        target = tmp_path / "outside.py"
    elif request.param == "excluded":
        target = lint_sandbox / "invalid" / "target.py"
    else:
        (lint_sandbox / ".rulepack.toml").unlink()
        target = lint_sandbox / "target.py"
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def _add_violating_subproject(lint_sandbox: Path, bare_except_source: str) -> None:
    subproject = lint_sandbox / "sub"
    (subproject / "lint" / "rules").mkdir(parents=True)
    (subproject / ".rulepack.toml").write_text("", encoding="utf-8")
    shutil.copy(
        lint_sandbox / "lint" / "rules" / "sample-error.yml",
        subproject / "lint" / "rules",
    )
    for folder in (lint_sandbox, subproject):
        (folder / "app.py").write_text(bare_except_source, encoding="utf-8")


@pytest.fixture
def javascript_rule(lint_sandbox: Path) -> Path:
    return lint_sandbox / "lint" / "rules" / "no_console_log.yml"


@pytest.fixture
def _write_javascript_violation(lint_sandbox: Path, javascript_rule: Path) -> None:
    """A JavaScript finding next to a Python file that only Python rules apply to."""
    javascript_rule.write_text(
        "id: no-console-log\nlanguage: javascript\nseverity: error\n"
        "message: No console.log\nrule:\n  pattern: console.log($A)\n",
        encoding="utf-8",
    )
    (lint_sandbox / "app.js").write_text("console.log(1)\n", encoding="utf-8")
    (lint_sandbox / "main.py").write_text("value = 1\n", encoding="utf-8")


@pytest.fixture
def severity_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(line=line, rule=severity, severity=severity)
        for line, severity in enumerate(("error", "warning", "info", "hint"), start=1)
    ]


@pytest.fixture
def make_runner(
    hook_event_ports: HookEventPorts, frozen_clock: Callable[[], float]
) -> Callable[..., HookRunner]:
    """A runner that starts now on a stopped clock, so its budget never runs out."""
    ports = replace(hook_event_ports, clock=frozen_clock)

    def make(*, event: HookEvent, min_severity: Severity | None = None) -> HookRunner:
        return HookRunner(
            event=event,
            started=frozen_clock(),
            ports=ports,
            min_severity=min_severity,
        )

    return make


@pytest.fixture
def two_project_scans(
    *, tmp_path: Path, finding_factory: type[FindingFactory]
) -> list[TrackedScan]:
    """More findings in each of two projects than one report holds."""
    return [
        TrackedScan(
            project=name,
            scan=judge_findings([
                finding_factory.build(file="a.py", line=line, rule=f"{name}-{line}")
                for line in range(1, 41)
            ]),
            scope=SessionScope(
                session="s", root=tmp_path / name, scanned_files={"a.py"}
            ),
        )
        for name in ("api", "web")
    ]
