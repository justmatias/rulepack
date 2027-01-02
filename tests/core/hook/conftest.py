import json
import math
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from polyfactory.pytest_plugin import register_fixture
from syrupy.assertion import SnapshotAssertion

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.harnesses.fake import FakeHookSettingsReader
from rulepack.adapters.sessions.fake import FakeSessionStateStore
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import LintError
from rulepack.core.hook import diagnose_hooks, plan_install, plan_uninstall
from rulepack.core.hook.format import STOP_CHAR_BUDGET, FindingsFormatter
from rulepack.core.hook.history import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    FindingsReporter,
)
from rulepack.core.hook.runner import HookRunner
from rulepack.core.models.config import (
    ProjectConfig,
    ResolvedConfig,
    ScanSettings,
)
from rulepack.core.models.hook import (
    CLAUDE_SETUP,
    HARNESS_SETUPS,
    BlockedPlan,
    DoctorCheck,
    HarnessSetup,
    HookEvent,
    PostEditInput,
    SessionScope,
    SessionState,
    SettingsPlan,
    TrackedScan,
)
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EmptySelection,
    Finding,
    JsonScanFindings,
    JsonScanResult,
    judge_findings,
)
from rulepack.core.ports import HookEventDeps, HookSetupDeps, LintDeps, WorkspaceVcs
from rulepack.core.shared import Severity, normalize_file_key
from tests.conftest import FindingFactory
from tests.helpers.pure import (
    DOCUMENTED_HOOK_FILES,
    HookFileCase,
    make_claude_hooks,
    remove_hook_event,
)
from tests.helpers.snapshots import scrub_roots

from .helpers import (
    BROKEN_CLAUDE_HOOKS,
    COVERAGE_CASES,
    INSTALL_CASES,
    LAYOUT_CASES,
    POST_EDIT_UNDER_STOP,
    REMOVAL_CASES,
    RETRIEVAL_COMMAND,
    UNLIMITED_BUDGET,
    BrokenHookCase,
    CoverageCase,
    FileState,
    LayoutCase,
    OtherScope,
    PlanCase,
    PostEditUnderStopCase,
    RecordingWorkspaceVcs,
    RemovalCase,
    SessionScan,
    make_file_state,
    render,
)


@register_fixture
class PrintFindingFactory(FindingFactory):
    rule = "no-print"
    message = "Use logging instead of print."
    note = None


@pytest.fixture(params=[90, 300, 400])
def tight_budget(request: pytest.FixtureRequest) -> int:
    return int(request.param)


@pytest.fixture
def scan_session(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    fake_state_store: FakeSessionStateStore,
    findings_reporter: FindingsReporter,
) -> Callable[..., SessionScan]:
    def run(
        *,
        findings: list[Finding],
        files: set[str] | None = None,
        budget: int = UNLIMITED_BUDGET,
        min_severity: Severity = "hint",
    ) -> SessionScan:
        scope = SessionScope(
            session="s",
            root=project_root,
            scanned_files=files
            if files is not None
            else {
                normalize_file_key(finding.file, root=project_root)
                for finding in findings
            },
        )
        reporter = replace(
            findings_reporter,
            min_severity=min_severity,
            formatter=FindingsFormatter(
                char_budget=budget, retrieval_command=RETRIEVAL_COMMAND
            ),
        )
        scan = TrackedScan(scan=judge_findings(findings), scope=scope)
        outcome = reporter.report([scan], projects=fake_projects)
        state = fake_state_store.states.get((project_root, "s"), SessionState())
        return SessionScan(lines=outcome.lines, state=state)

    return run


@pytest.fixture
def _change_each_source_once_it_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    read_source_lines = FakeProjectStore.read_source_lines

    def read_then_change(projects: FakeProjectStore, path: Path) -> list[str]:
        lines = read_source_lines(projects, path)
        projects.files[path] = "changed()\n"
        return lines

    monkeypatch.setattr(FakeProjectStore, "read_source_lines", read_then_change)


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
def sample_error_finding(finding_factory: type[FindingFactory]) -> Finding:
    return finding_factory.build(
        file="target.py",
        line=3,
        rule="sample-error",
        severity="error",
        message="Bare except",
    )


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
def fake_state_store() -> FakeSessionStateStore:
    return FakeSessionStateStore()


@pytest.fixture
def fake_hook_reader() -> FakeHookSettingsReader:
    return FakeHookSettingsReader()


@pytest.fixture
def write_fake_hook_file(
    fake_hook_reader: FakeHookSettingsReader,
) -> Callable[[Path, object], None]:
    def write(path: Path, document: object) -> None:
        if isinstance(document, bytes):
            fake_hook_reader.files[path] = document
        elif isinstance(document, str):
            fake_hook_reader.files[path] = document.encode("utf-8")
        else:
            fake_hook_reader.files[path] = json.dumps(document).encode("utf-8")

    return write


@pytest.fixture
def hook_event_deps(
    *,
    fake_lint_deps: LintDeps,
    fake_state_store: FakeSessionStateStore,
    frozen_clock: Callable[[], float],
) -> HookEventDeps:
    return HookEventDeps(
        lint=fake_lint_deps, state_store=fake_state_store, clock=frozen_clock
    )


@pytest.fixture
def findings_reporter(
    fake_state_store: FakeSessionStateStore, frozen_clock: Callable[[], float]
) -> FindingsReporter:
    return FindingsReporter(
        state_store=fake_state_store,
        clock=frozen_clock,
        min_severity="hint",
        deadline=math.inf,
        formatter=FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET, retrieval_command=RETRIEVAL_COMMAND
        ),
    )


@pytest.fixture(params=["config-file", "personal-rules"])
def _use_project_outside_git(
    *,
    request: pytest.FixtureRequest,
    project_root: Path,
    fake_home: Path,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
) -> None:
    if request.param == "config-file":
        fake_projects.configs[project_root] = make_config(git_root=None)
        return
    fake_projects.configs.clear()
    fake_projects.user_rules = fake_home / ".config" / "rulepack" / "lint" / "rules"


@pytest.fixture
def violating_target(project_root: Path) -> Path:
    return project_root / "target.py"


@pytest.fixture
def build_hook_deps(
    *,
    hook_event_deps: HookEventDeps,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
    fake_vcs: FakeWorkspaceVcs,
) -> Callable[..., HookEventDeps]:
    # pylint: disable-next=too-many-arguments  # optional fake overrides for tests
    def build(
        *,
        json_result: JsonScanResult | None = None,
        scan_error: Exception | None = None,
        projects_by_dir: dict[Path, JsonScanResult] | None = None,
        vcs: WorkspaceVcs | None = None,
        changed_lines: ChangedLines | None = None,
        changes: EmptySelection | ChangedSelection | None = None,
        clock: Callable[[], float] | None = None,
    ) -> HookEventDeps:
        scanner = replace(
            fake_scanner,
            json=json_result if json_result is not None else fake_scanner.json,
            scan_error=scan_error,
        )
        by_dir = {
            directory: replace(fake_project, scanner=replace(fake_scanner, json=result))
            for directory, result in (projects_by_dir or {}).items()
        }
        engine = replace(
            fake_engine,
            project=replace(fake_project, scanner=scanner),
            projects_by_dir=by_dir,
        )
        resolved_vcs: WorkspaceVcs = (
            vcs
            if vcs is not None
            else replace(
                fake_vcs,
                changes=changes if changes is not None else fake_vcs.changes,
                changed_lines=changed_lines
                if changed_lines is not None
                else fake_vcs.changed_lines,
            )
        )
        return replace(
            hook_event_deps,
            clock=clock if clock is not None else hook_event_deps.clock,
            lint=replace(hook_event_deps.lint, engine=engine, vcs=resolved_vcs),
        )

    return build


@pytest.fixture
def violating_deps(
    *,
    build_hook_deps: Callable[..., HookEventDeps],
    fake_projects: FakeProjectStore,
    violating_target: Path,
    bare_except_source: str,
    sample_error_finding: Finding,
) -> HookEventDeps:
    fake_projects.files[violating_target] = bare_except_source
    return build_hook_deps(
        json_result=JsonScanFindings(
            findings=[sample_error_finding], files={Path("target.py")}
        ),
        changed_lines=ChangedLines(untracked={violating_target.name}),
    )


@pytest.fixture
def post_edit_runner(make_runner: Callable[..., HookRunner]) -> HookRunner:
    return make_runner(event="post-edit")


@pytest.fixture
# pylint: disable-next=too-many-arguments  # setup for a two-project edit
def two_project_edit(
    *,
    project_root: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
    sample_error_finding: Finding,
    build_hook_deps: Callable[..., HookEventDeps],
) -> Callable[..., tuple[HookEventDeps, PostEditInput]]:
    subproject = project_root / "sub"
    fake_projects.configs[subproject] = make_config(
        root=subproject, git_root=project_root
    )
    paths = [project_root / "app.py", subproject / "app.py"]
    for path in paths:
        fake_projects.files[path] = bare_except_source
    finding = sample_error_finding.model_copy(update={"file": "app.py", "line": 3})

    def edit(
        *,
        subproject_scan: JsonScanResult | None = None,
        session_id: str = "",
    ) -> tuple[HookEventDeps, PostEditInput]:
        scan = JsonScanFindings(findings=[finding], files={Path("app.py")})
        deps = build_hook_deps(
            projects_by_dir={
                project_root / "lint": scan,
                subproject / "lint": (
                    subproject_scan if subproject_scan is not None else scan
                ),
            },
            changed_lines=ChangedLines(untracked={"app.py"}),
        )
        request = PostEditInput(
            directory=project_root, paths=paths, session_id=session_id
        )
        return deps, request

    return edit


@pytest.fixture
def recording_vcs(fake_vcs: WorkspaceVcs) -> RecordingWorkspaceVcs:
    return RecordingWorkspaceVcs(inner=fake_vcs)


@pytest.fixture
def _fail_changed_lines(recording_vcs: RecordingWorkspaceVcs) -> None:
    recording_vcs.errors.append(LintError("git diff failed"))


@pytest.fixture
def frozen_hook_runner(
    violating_deps: HookEventDeps, recording_vcs: RecordingWorkspaceVcs
) -> HookRunner:
    started = 1e9
    deps = replace(
        violating_deps,
        clock=lambda: started,
        lint=replace(violating_deps.lint, vcs=recording_vcs),
    )
    return HookRunner(event="post-edit", started=started, deps=deps)


@pytest.fixture(params=list(LAYOUT_CASES.values()), ids=list(LAYOUT_CASES))
def layout_case(request: pytest.FixtureRequest) -> LayoutCase:
    return request.param


@pytest.fixture
def _write_stop_hook_settings(
    project_root: Path, write_fake_hook_file: Callable[[Path, object], None]
) -> None:
    write_fake_hook_file(
        project_root / ".claude" / "settings.json",
        '{"hooks": {"Stop": [{"command": "rulepack hook stop"}]}}',
    )


@pytest.fixture
def hook_setup_deps(
    fake_projects: FakeProjectStore, fake_hook_reader: FakeHookSettingsReader
) -> HookSetupDeps:
    return HookSetupDeps(
        projects=fake_projects,
        hook_files=fake_hook_reader,
        is_executable_available=lambda _: False,
    )


@pytest.fixture
def installed_setup_deps(hook_setup_deps: HookSetupDeps) -> HookSetupDeps:
    return replace(
        hook_setup_deps,
        is_executable_available=lambda name: name != "missing-tool",
    )


@pytest.fixture
def diagnose(
    *,
    project_root: Path,
    fake_home: Path,
    installed_setup_deps: HookSetupDeps,
) -> Callable[[], list[DoctorCheck]]:
    return partial(
        diagnose_hooks,
        directory=project_root,
        home=fake_home,
        deps=installed_setup_deps,
    )


@pytest.fixture
def report_snapshot(
    *, snapshot: SnapshotAssertion, project_root: Path, fake_home: Path
) -> SnapshotAssertion:
    return scrub_roots(
        snapshot=snapshot,
        placeholders={project_root: "<ROOT>", fake_home: "<HOME>"},
    )


@pytest.fixture
def claude_settings_path(project_root: Path) -> Path:
    return project_root / ".claude" / "settings.json"


@pytest.fixture
def claude_local_settings_path(project_root: Path) -> Path:
    return project_root / ".claude" / "settings.local.json"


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
    project_root: Path,
    fake_home: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> HookFileCase:
    base = fake_home if documented_case.in_home else project_root
    path = base / documented_case.path
    write_fake_hook_file(
        path, request.param + json.dumps(documented_case.document).encode("utf-8")
    )
    return documented_case


@pytest.fixture(params=list(COVERAGE_CASES.values()), ids=list(COVERAGE_CASES))
def coverage_case(request: pytest.FixtureRequest) -> CoverageCase:
    return request.param


@pytest.fixture
def _write_project_and_user_hooks(
    *,
    coverage_case: CoverageCase,
    project_root: Path,
    fake_home: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(
        project_root / coverage_case.project_path, coverage_case.document
    )
    write_fake_hook_file(fake_home / coverage_case.user_path, coverage_case.document)


@pytest.fixture(params=["post-edit", "stop"])
def _write_single_event_hooks(
    *,
    request: pytest.FixtureRequest,
    coverage_case: CoverageCase,
    project_root: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    harness_event = (
        coverage_case.stop_event
        if request.param == "stop"
        else coverage_case.post_edit_event
    )
    write_fake_hook_file(
        project_root / coverage_case.project_path,
        remove_hook_event(coverage_case.document, harness_event),
    )


@pytest.fixture(
    params=list(POST_EDIT_UNDER_STOP.values()), ids=list(POST_EDIT_UNDER_STOP)
)
def post_edit_under_stop(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> PostEditUnderStopCase:
    case: PostEditUnderStopCase = request.param
    handlers = [
        {"type": "command", "command": command}
        for command in (case.command, "rulepack hook stop")
    ]
    write_fake_hook_file(
        claude_settings_path, {"hooks": {"Stop": [{"hooks": handlers}]}}
    )
    return case


@pytest.fixture(
    params=list(BROKEN_CLAUDE_HOOKS.values()), ids=list(BROKEN_CLAUDE_HOOKS)
)
def broken_hooks_failure(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> str:
    case: BrokenHookCase = request.param
    write_fake_hook_file(claude_settings_path, case.document)
    return f"fail Claude Code .claude/settings.json{case.failure}"


@pytest.fixture
def _write_claude_hooks(
    claude_settings_path: Path, write_fake_hook_file: Callable[[Path, object], None]
) -> None:
    write_fake_hook_file(claude_settings_path, make_claude_hooks())


@pytest.fixture
def plan_for_install(
    *, project_root: Path, fake_home: Path, hook_setup_deps: HookSetupDeps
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
            directory=project_root,
            home=home or fake_home,
            deps=hook_setup_deps,
        )

    return plan


@pytest.fixture
def plan_for_uninstall(
    *, project_root: Path, fake_home: Path, hook_setup_deps: HookSetupDeps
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
            directory=project_root,
            home=home or fake_home,
            deps=hook_setup_deps,
        )

    return plan


@pytest.fixture(params=["install", "uninstall"])
def plan(*, request: pytest.FixtureRequest) -> PlanCase:
    call: Callable[..., SettingsPlan | BlockedPlan] = request.getfixturevalue(
        f"plan_for_{request.param}"
    )
    return PlanCase(kind=str(request.param), call=call)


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
    project_root: Path,
    fake_home: Path,
) -> Path:
    case = INSTALL_CASES[harness_setup.slug]
    if user_scope:
        return fake_home / case.user_path
    return project_root / case.project_path


@pytest.fixture(params=["missing", "blank", "empty object", "populated", "installed"])
def file_state(
    *,
    request: pytest.FixtureRequest,
    harness_setup: HarnessSetup,
    settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> FileState:
    state = make_file_state(case=INSTALL_CASES[harness_setup.slug], state=request.param)
    if state.before is not None:
        write_fake_hook_file(settings_path, state.before)
    return state


@pytest.fixture(params=["", "\ufeff"], ids=["utf8", "utf8-bom"])
def populated_text(
    *,
    request: pytest.FixtureRequest,
    harness_setup: HarnessSetup,
    settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> str:
    case = INSTALL_CASES[harness_setup.slug]
    text = f"{request.param}{render(case.populated, indent=4)}"
    write_fake_hook_file(settings_path, text)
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
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_settings_path, request.param)


@pytest.fixture(params=["{not json", None], ids=["syntax", "directory"])
def _write_broken_local_settings(
    *,
    request: pytest.FixtureRequest,
    claude_local_settings_path: Path,
    fake_hook_reader: FakeHookSettingsReader,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    if request.param is None:
        fake_hook_reader.files[claude_local_settings_path] = IsADirectoryError(
            "is a directory"
        )
    else:
        write_fake_hook_file(claude_local_settings_path, request.param)


@pytest.fixture(params=[b"", b"\xef\xbb\xbf \r\n"], ids=["empty", "bom-whitespace"])
def _write_blank_local_settings(
    *,
    request: pytest.FixtureRequest,
    claude_local_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_local_settings_path, request.param)


@pytest.fixture(params=list(REMOVAL_CASES.values()), ids=list(REMOVAL_CASES))
def removal_case(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> RemovalCase:
    case: RemovalCase = request.param
    write_fake_hook_file(claude_settings_path, render(case.before))
    return case


@pytest.fixture(params=[False, True], ids=["project", "user"])
def other_scope(
    *,
    request: pytest.FixtureRequest,
    project_root: Path,
    fake_home: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> OtherScope:
    user_holds_hooks: bool = request.param
    base = fake_home if user_holds_hooks else project_root
    write_fake_hook_file(base / ".claude" / "settings.json", make_claude_hooks())
    shown = "~/.claude/settings.json" if user_holds_hooks else ".claude/settings.json"
    return OtherScope(changed_user_scope=not user_holds_hooks, shown=shown)


@pytest.fixture(
    params=["no-config", "nested-repository", "outside-workspace", "excluded"]
)
def unscannable_edit(
    *,
    request: pytest.FixtureRequest,
    project_root: Path,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
    bare_except_source: str,
) -> Path:
    if request.param == "nested-repository":
        nested = project_root / "nested"
        fake_projects.git_roots.add(nested)
        target = nested / "target.py"
    elif request.param == "outside-workspace":
        target = project_root.parent / "outside.py"
    elif request.param == "excluded":
        fake_projects.configs[project_root] = make_config(
            values=ProjectConfig(scan=ScanSettings(exclude=["invalid/**"]))
        )
        target = project_root / "invalid" / "target.py"
    else:
        fake_projects.configs.clear()
        target = project_root / "target.py"
    fake_projects.files[target] = bare_except_source
    return target


@pytest.fixture
def severity_findings(finding_factory: type[FindingFactory]) -> list[Finding]:
    return [
        finding_factory.build(line=line, rule=severity, severity=severity)
        for line, severity in enumerate(("error", "warning", "info", "hint"), start=1)
    ]


@pytest.fixture
def make_runner(hook_event_deps: HookEventDeps) -> Callable[..., HookRunner]:

    def make(
        *,
        event: HookEvent,
        min_severity: Severity | None = None,
        deps: HookEventDeps | None = None,
        started: float = math.inf,
    ) -> HookRunner:
        return HookRunner(
            event=event,
            started=started,
            deps=deps or hook_event_deps,
            min_severity=min_severity,
        )

    return make


@pytest.fixture
def two_project_scans(
    *, project_root: Path, finding_factory: type[FindingFactory]
) -> list[TrackedScan]:
    return [
        TrackedScan(
            project=name,
            scan=judge_findings([
                finding_factory.build(file="a.py", line=line, rule=f"{name}-{line}")
                for line in range(1, 41)
            ]),
            scope=SessionScope(
                session="s", root=project_root / name, scanned_files={"a.py"}
            ),
        )
        for name in ("api", "web")
    ]
