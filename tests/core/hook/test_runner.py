import math
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import FakePreparedScanner
from rulepack.adapters.sessions.fake import FakeSessionStateStore
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import ConfigError, DeadlineExceededError, LintError
from rulepack.core.hook import run_hook_event
from rulepack.core.hook.runner import HOOK_TIMEOUT, HookRunner, resolve_hook_config
from rulepack.core.lint.scan import NO_FILES_TO_SCAN
from rulepack.core.models.config import (
    GitSource,
    ProjectLocation,
    ResolvedConfig,
)
from rulepack.core.models.hook import (
    HookEvent,
    PostEditInput,
    ProjectScan,
    SessionState,
    StopInput,
    TrackedScan,
)
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EngineError,
    FileListTarget,
    Finding,
    JsonScanFindings,
    StepPassed,
    StepSkipped,
    judge_findings,
)
from rulepack.core.ports import HookEventDeps, LintDeps
from rulepack.core.shared import Severity
from tests.conftest import FindingFactory

from .helpers import RecordingWorkspaceVcs


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    *,
    project_root: Path,
    hook_event_deps: HookEventDeps,
) -> None:
    runner = HookRunner(
        event="stop",
        started=-math.inf,
        deps=hook_event_deps,
    )
    request = StopInput(directory=project_root, session_id="", continuation=False)

    with pytest.raises(DeadlineExceededError, match="time budget exhausted"):
        list(runner.scan(request))


def test_post_edit_reports_a_finding_when_an_edited_file_breaks_a_rule(
    *,
    project_root: Path,
    violating_target: Path,
    violating_deps: HookEventDeps,
    make_runner: Callable[..., HookRunner],
) -> None:
    runner = make_runner(event="post-edit", deps=violating_deps)
    request = PostEditInput(
        directory=project_root, paths=[violating_target], session_id=""
    )

    report = runner.report(list(runner.scan(request)))

    assert any("sample-error" in line for line in report)


def test_post_edit_reports_nothing_when_no_rule_applies_to_the_edited_file(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    build_hook_deps: Callable[..., HookEventDeps],
    make_runner: Callable[..., HookRunner],
) -> None:
    notes = project_root / "notes.md"
    fake_projects.files[notes] = "# notes\n"
    deps = build_hook_deps(json_result=JsonScanFindings(findings=[], files=set()))
    runner = make_runner(event="post-edit", deps=deps)
    request = PostEditInput(directory=project_root, paths=[notes], session_id="")

    scans = list(runner.scan(request))

    assert [item.scan for item in scans] == [StepSkipped(reason=NO_FILES_TO_SCAN)]
    assert not runner.report(scans)


@pytest.mark.usefixtures("_fail_changed_lines")
def test_post_edit_keeps_every_finding_when_git_cannot_answer(
    *, project_root: Path, violating_target: Path, frozen_hook_runner: HookRunner
) -> None:
    request = PostEditInput(
        directory=project_root, paths=[violating_target], session_id=""
    )

    report = frozen_hook_runner.report(list(frozen_hook_runner.scan(request)))

    assert any("sample-error" in line for line in report)


def test_post_edit_caps_attribution_when_an_edited_file_has_a_finding(
    *,
    project_root: Path,
    violating_target: Path,
    frozen_hook_runner: HookRunner,
    recording_vcs: RecordingWorkspaceVcs,
) -> None:
    request = PostEditInput(
        directory=project_root, paths=[violating_target], session_id=""
    )

    list(frozen_hook_runner.scan(request))

    assert recording_vcs.time_limits == [HOOK_TIMEOUT]


# pylint: disable-next=too-many-arguments  # fixtures for multi-file scan
def test_post_edit_asks_git_only_about_files_when_they_have_findings(
    *,
    project_root: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    sample_error_finding: Finding,
    build_hook_deps: Callable[..., HookEventDeps],
    recording_vcs: RecordingWorkspaceVcs,
) -> None:
    broken = project_root / "broken.py"
    clean = project_root / "clean.py"
    fake_projects.files[broken] = bare_except_source
    fake_projects.files[clean] = "x = 1\n"
    finding = sample_error_finding.model_copy(update={"file": "broken.py"})
    started = 1e9
    deps = build_hook_deps(
        json_result=JsonScanFindings(
            findings=[finding], files={Path("broken.py"), Path("clean.py")}
        ),
        vcs=recording_vcs,
        clock=lambda: started,
    )
    runner = HookRunner(event="post-edit", started=started, deps=deps)
    request = PostEditInput(
        directory=project_root, paths=[broken, clean], session_id=""
    )

    list(runner.scan(request))

    assert recording_vcs.asked_files == [{"broken.py"}]


def test_run_reports_finished_findings_once_when_a_later_project_keeps_failing(
    *,
    project_root: Path,
    violating_target: Path,
    violating_deps: HookEventDeps,
    fake_projects: FakeProjectStore,
) -> None:
    nested = project_root / "nested"
    fake_projects.files[nested / "clean.py"] = "value = 1\n"
    fake_projects.locations[nested] = ProjectLocation(
        root=nested, config_file=nested / ".rulepack.toml", git_root=project_root
    )
    fake_projects.configs[nested] = ConfigError("not_a_setting: Extra inputs")
    request = PostEditInput(
        directory=project_root,
        paths=[violating_target, nested / "clean.py"],
        session_id="two-projects",
    )
    run = partial(
        run_hook_event,
        request=request,
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=math.inf,
        deps=violating_deps,
    )

    outcome = run()
    repeated = run()

    assert any("sample-error" in line for line in outcome.lines)
    assert repeated.lines == []
    for [warning] in (outcome.warnings, repeated.warnings):
        assert warning.startswith("rulepack hook: scan incomplete: ")
        assert "not_a_setting" in warning


def test_run_reports_ast_grep_timeout_when_engine_scan_times_out(
    *,
    project_root: Path,
    violating_target: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    build_hook_deps: Callable[..., HookEventDeps],
) -> None:
    fake_projects.files[violating_target] = bare_except_source
    deps = build_hook_deps(scan_error=LintError("ast-grep scan timed out after 300s"))

    outcome = run_hook_event(
        request=PostEditInput(
            directory=project_root, paths=[violating_target], session_id=""
        ),
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=math.inf,
        deps=deps,
    )

    assert not outcome.lines
    [warning] = outcome.warnings
    assert (
        warning == "rulepack hook: scan incomplete: ast-grep scan timed out after 300s"
    )


def test_stop_drops_a_finding_when_the_vcs_reports_no_changed_line(
    *,
    project_root: Path,
    violating_target: Path,
    violating_deps: HookEventDeps,
) -> None:
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(untracked={violating_target.name}),
    )
    runner = HookRunner(
        event="stop",
        started=math.inf,
        deps=replace(violating_deps, lint=replace(violating_deps.lint, vcs=workspace)),
    )
    request = StopInput(directory=project_root, session_id="", continuation=False)
    touched = runner.report(list(runner.scan(request)))
    assert any("sample-error" in line for line in touched)
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(),
    )
    lint = replace(violating_deps.lint, vcs=workspace)
    runner = replace(runner, deps=replace(violating_deps, lint=lint))

    report = runner.report(list(runner.scan(request)))

    assert not report


def test_post_edit_scans_nothing_when_no_project_claims_the_edited_file(
    *, project_root: Path, unscannable_edit: Path, post_edit_runner: HookRunner
) -> None:
    request = PostEditInput(
        directory=project_root, paths=[unscannable_edit], session_id=""
    )

    assert not list(post_edit_runner.scan(request))


# pylint: disable-next=too-many-arguments  # fixtures for edited-file isolation
def test_post_edit_scans_only_the_edited_file_when_another_file_breaks_a_rule(
    *,
    project_root: Path,
    violating_target: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    fake_scanner: FakePreparedScanner,
    post_edit_runner: HookRunner,
) -> None:
    fake_projects.files[violating_target] = bare_except_source
    edited = project_root / "edited.py"
    fake_projects.files[edited] = "value = 1\n"
    request = PostEditInput(directory=project_root, paths=[edited], session_id="")

    assert not post_edit_runner.report(list(post_edit_runner.scan(request)))
    assert fake_scanner.scanned_targets == [FileListTarget(files=["edited.py"])]


# pylint: disable-next=too-many-arguments  # multi-project fixture setup
def test_post_edit_labels_each_project_when_a_patch_edits_two_of_them(
    *,
    project_root: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
    sample_error_finding: Finding,
    build_hook_deps: Callable[..., HookEventDeps],
    make_runner: Callable[..., HookRunner],
) -> None:
    subproject = project_root / "sub"
    fake_projects.configs[subproject] = make_config(
        root=subproject, git_root=project_root
    )
    paths = [project_root / "app.py", subproject / "app.py"]
    for path in paths:
        fake_projects.files[path] = bare_except_source
    scan = JsonScanFindings(
        findings=[
            sample_error_finding.model_copy(update={"file": "app.py", "line": 3})
        ],
        files={Path("app.py")},
    )
    deps = build_hook_deps(
        projects_by_dir={project_root / "lint": scan, subproject / "lint": scan},
        changed_lines=ChangedLines(untracked={"app.py"}),
    )
    request = PostEditInput(directory=project_root, paths=paths, session_id="")
    runner = make_runner(event="post-edit", deps=deps)

    report = runner.report(list(runner.scan(request)))

    assert [line.partition(" sample-error")[0] for line in report] == [
        "app.py:3",
        "sub/app.py:3",
    ]


def test_stop_scans_nothing_when_it_continues_an_earlier_stop(
    *, project_root: Path, make_runner: Callable[..., HookRunner]
) -> None:
    request = StopInput(directory=project_root, session_id="", continuation=True)

    assert not list(make_runner(event="stop").scan(request))


def test_stop_skips_pack_loading_when_nothing_is_uncommitted(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    make_team_config: Callable[..., ResolvedConfig],
    make_runner: Callable[..., HookRunner],
) -> None:
    """The consumer is unlocked, so loading its packs would fail."""
    fake_projects.configs[project_root] = make_team_config(
        source=GitSource(git="https://example.invalid/team.git", ref="main")
    )
    request = StopInput(directory=project_root, session_id="", continuation=False)

    scans = list(make_runner(event="stop").scan(request))

    assert scans == [ProjectScan(scan=StepPassed())]


def test_stop_marks_a_file_unscanned_when_no_rule_applies_to_it(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    build_hook_deps: Callable[..., HookEventDeps],
    make_runner: Callable[..., HookRunner],
) -> None:
    app_js = project_root / "app.js"
    main_py = project_root / "main.py"
    fake_projects.files[app_js] = "console.log(1)\n"
    fake_projects.files[main_py] = "value = 1\n"
    changes = ChangedSelection(files=[app_js, main_py], diff_base=None)
    request = StopInput(directory=project_root, session_id="s", continuation=False)
    with_rule_deps = build_hook_deps(
        json_result=JsonScanFindings(
            findings=[], files={Path("app.js"), Path("main.py")}
        ),
        changes=changes,
    )
    without_rule_deps = build_hook_deps(
        json_result=JsonScanFindings(findings=[], files={Path("main.py")}),
        changes=changes,
    )

    [with_rule] = make_runner(event="stop", deps=with_rule_deps).scan(request)
    [without_rule] = make_runner(event="stop", deps=without_rule_deps).scan(request)

    assert isinstance(with_rule, TrackedScan)
    assert isinstance(without_rule, TrackedScan)
    assert "app.js" in with_rule.scope.scanned_files
    assert "app.js" not in without_rule.scope.scanned_files
    assert "main.py" in without_rule.scope.scanned_files


@pytest.mark.parametrize(
    ("event", "min_severity", "shown"),
    [
        ("post-edit", None, ["error"]),
        ("stop", None, ["error", "warning"]),
        ("post-edit", "hint", ["error", "warning", "info", "hint"]),
    ],
)
def test_report_keeps_the_event_threshold_when_severities_are_mixed(
    *,
    event: HookEvent,
    min_severity: Severity | None,
    shown: list[str],
    severity_findings: list[Finding],
    make_runner: Callable[..., HookRunner],
) -> None:
    runner = make_runner(event=event, min_severity=min_severity)

    report = runner.report([ProjectScan(scan=judge_findings(severity_findings))])

    assert [line.split()[1].rstrip(":") for line in report] == shown


@pytest.mark.parametrize(
    ("event", "personal", "command"),
    [
        ("post-edit", False, "rulepack lint --json"),
        ("post-edit", True, "rulepack lint --json --personal-rules"),
        ("stop", False, "rulepack lint --json --changed"),
        ("stop", True, "rulepack lint --json --personal-rules --changed"),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_report_names_the_retrieval_command_when_findings_are_omitted(
    *,
    event: HookEvent,
    personal: bool,
    command: str,
    fake_home: Path,
    fake_projects: FakeProjectStore,
    finding_factory: type[FindingFactory],
    make_runner: Callable[..., HookRunner],
) -> None:
    if personal:
        fake_projects.user_rules = fake_home / ".config" / "rulepack" / "lint" / "rules"
    findings = [
        finding_factory.build(line=line, severity="error") for line in range(1, 200)
    ]

    report = make_runner(event=event).report([
        ProjectScan(scan=judge_findings(findings))
    ])

    assert f"`{command}`" in report[-1]


def test_hook_config_resolves_when_only_personal_rules_exist(
    *,
    project_root: Path,
    fake_home: Path,
    fake_projects: FakeProjectStore,
    fake_lint_deps: LintDeps,
) -> None:
    fake_projects.configs.clear()
    assert resolve_hook_config(project_root, deps=fake_lint_deps) is None
    fake_projects.user_rules = fake_home / ".config" / "rulepack" / "lint" / "rules"

    assert resolve_hook_config(project_root, deps=fake_lint_deps) is not None


def test_run_repeats_findings_when_the_session_has_no_id(
    *, project_root: Path, violating_target: Path, violating_deps: HookEventDeps
) -> None:
    run = partial(
        run_hook_event,
        request=PostEditInput(
            directory=project_root, paths=[violating_target], session_id=""
        ),
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=math.inf,
        deps=violating_deps,
    )

    first = run()

    assert first.lines
    assert run() == first


def test_run_leaves_history_alone_when_the_time_budget_is_spent(
    *,
    project_root: Path,
    violating_target: Path,
    fake_state_store: FakeSessionStateStore,
    violating_deps: HookEventDeps,
) -> None:
    history = SessionState(files={violating_target.name: {"key:1": 1}})
    with fake_state_store.transaction(timeout=0) as states:
        states.save(root=project_root, session="s", state=history)

    outcome = run_hook_event(
        request=PostEditInput(
            directory=project_root, paths=[violating_target], session_id="s"
        ),
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=-math.inf,
        deps=violating_deps,
    )

    assert outcome.lines == []
    assert outcome.warnings == [
        "rulepack hook: scan incomplete: timed out (time budget exhausted)"
    ]
    with fake_state_store.transaction(timeout=0) as states:
        assert states.load(root=project_root, session="s") == history


# pylint: disable-next=too-many-arguments  # multi-project fixture setup
def test_post_edit_reports_both_projects_when_one_has_an_engine_error(
    *,
    project_root: Path,
    bare_except_source: str,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
    sample_error_finding: Finding,
    build_hook_deps: Callable[..., HookEventDeps],
    make_runner: Callable[..., HookRunner],
) -> None:
    subproject = project_root / "sub"
    fake_projects.configs[subproject] = make_config(
        root=subproject, git_root=project_root
    )
    paths = [project_root / "app.py", subproject / "app.py"]
    for path in paths:
        fake_projects.files[path] = bare_except_source
    finding = sample_error_finding.model_copy(update={"file": "app.py", "line": 3})
    deps = build_hook_deps(
        projects_by_dir={
            project_root / "lint": JsonScanFindings(
                findings=[finding], files={Path("app.py")}
            ),
            subproject / "lint": EngineError(messages=["broken.yml: missing rule"]),
        },
        changed_lines=ChangedLines(untracked={"app.py"}),
    )
    request = PostEditInput(directory=project_root, paths=paths, session_id="s")
    # The stop budget leaves room for both projects.
    runner = make_runner(event="stop", deps=deps)

    report = runner.report(list(runner.scan(request)))

    assert any("broken.yml" in line for line in report)
    assert any(line.startswith("app.py:3 sample-error") for line in report)


def test_post_edit_scans_from_the_working_directory_when_there_is_no_repository(
    *,
    project_root: Path,
    violating_target: Path,
    fake_projects: FakeProjectStore,
    make_team_config: Callable[..., ResolvedConfig],
    violating_deps: HookEventDeps,
) -> None:
    """A path source is read on each run, without a lock."""
    fake_projects.configs[project_root] = make_team_config(git_root=None)
    runner = HookRunner(event="post-edit", started=math.inf, deps=violating_deps)
    request = PostEditInput(
        directory=project_root, paths=[violating_target], session_id=""
    )

    report = runner.report(list(runner.scan(request)))

    assert any("sample-error" in line for line in report)


def test_stop_scans_nothing_when_the_repository_has_no_config(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    make_runner: Callable[..., HookRunner],
) -> None:
    fake_projects.configs.clear()
    fake_projects.locations[project_root] = ProjectLocation(
        root=project_root, config_file=None, git_root=project_root
    )
    request = StopInput(directory=project_root, session_id="s", continuation=False)

    scans = list(make_runner(event="stop").scan(request))

    assert scans == [ProjectScan(scan=StepPassed())]
