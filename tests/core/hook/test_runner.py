import json
import math
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.adapters.harnesses import select_harness
from rulepack.adapters.sessions import SqliteSessionStateStore
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import DeadlineExceededError
from rulepack.core.hook import run_hook_event
from rulepack.core.hook.runner import HOOK_TIMEOUT, HookRunner, resolve_hook_config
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
    Finding,
    StepPassed,
    judge_findings,
)
from rulepack.core.ports import HookEventPorts, LintPorts
from rulepack.core.shared import Severity
from tests.conftest import FindingFactory
from tests.helpers.integration import write_broken_rule, write_user_rule


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    *,
    lint_sandbox: Path,
    hook_event_ports: HookEventPorts,
) -> None:
    runner = HookRunner(
        event="stop",
        started=-math.inf,
        ports=hook_event_ports,
    )
    request = StopInput(directory=lint_sandbox, session_id="", continuation=False)

    with pytest.raises(DeadlineExceededError, match="time budget exhausted"):
        list(runner.scan(request))


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_reports_a_finding_when_an_edited_file_breaks_a_rule(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("try:\n    pass\nexcept:\n    pass\n", encoding="utf-8")
    request = PostEditInput(directory=lint_sandbox, paths=[target], session_id="")

    report = post_edit_runner.report(list(post_edit_runner.scan(request)))

    assert any("sample-error" in line for line in report)


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_reports_nothing_when_no_rule_applies_to_the_edited_file(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    notes = lint_sandbox / "notes.md"
    notes.write_text("# notes\n", encoding="utf-8")
    request = PostEditInput(directory=lint_sandbox, paths=[notes], session_id="")

    assert not post_edit_runner.report(list(post_edit_runner.scan(request)))


@pytest.mark.usefixtures(
    "_commit_violating_target", "_fail_changed_lines", "_remove_hook_timeout"
)
def test_post_edit_keeps_every_finding_when_git_cannot_answer(
    *, lint_sandbox: Path, violating_target: Path, post_edit_runner: HookRunner
) -> None:
    request = PostEditInput(
        directory=lint_sandbox, paths=[violating_target], session_id=""
    )

    report = post_edit_runner.report(list(post_edit_runner.scan(request)))

    assert any("sample-error" in line for line in report)


@pytest.mark.usefixtures("_spy_on_subprocess")
def test_post_edit_caps_attribution_when_an_edited_file_has_a_finding(
    *, lint_sandbox: Path, frozen_hook_runner: HookRunner, subprocess_spy: Mock
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("try:\n    pass\nexcept:\n    pass\n", encoding="utf-8")
    request = PostEditInput(directory=lint_sandbox, paths=[target], session_id="")

    list(frozen_hook_runner.scan(request))

    [timeout] = [
        call.kwargs["timeout"]
        for call in subprocess_spy.call_args_list
        if "-U0" in call.args[0]
    ]
    assert timeout == HOOK_TIMEOUT


@pytest.mark.usefixtures("_spy_on_subprocess", "_remove_hook_timeout")
def test_post_edit_asks_git_only_about_files_when_they_have_findings(
    *, lint_sandbox: Path, post_edit_runner: HookRunner, subprocess_spy: Mock
) -> None:
    broken = lint_sandbox / "broken.py"
    broken.write_text("try:\n    pass\nexcept:\n    pass\n", encoding="utf-8")
    clean = lint_sandbox / "clean.py"
    clean.write_text("x = 1\n", encoding="utf-8")
    request = PostEditInput(
        directory=lint_sandbox, paths=[broken, clean], session_id=""
    )

    list(post_edit_runner.scan(request))

    [command] = [
        call.args[0] for call in subprocess_spy.call_args_list if "-U0" in call.args[0]
    ]
    assert command[command.index("--") + 1 :] == ["broken.py"]


@pytest.mark.usefixtures(
    "_write_violating_target",
    "_write_broken_nested_config",
    "_remove_hook_timeout",
)
def test_run_reports_finished_findings_once_when_a_later_project_keeps_failing(
    *,
    two_project_payload: str,
    hook_event_ports: HookEventPorts,
) -> None:
    run = partial(
        run_hook_event,
        request=select_harness(two_project_payload, "post-edit").request,
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=0.0,
        ports=hook_event_ports,
    )

    outcome = run()
    repeated = run()

    assert any("sample-error" in line for line in outcome.lines)
    assert repeated.lines == []
    for [warning] in (outcome.warnings, repeated.warnings):
        assert warning.startswith("rulepack hook: scan incomplete: ")
        assert "not_a_setting" in warning


@pytest.mark.usefixtures(
    "_write_violating_target",
    "_time_out_subprocess",
    "_remove_hook_timeout",
)
def test_run_reports_ast_grep_timeout_when_scan_subprocess_times_out(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    hook_event_ports: HookEventPorts,
) -> None:
    payload = json.dumps({
        "cwd": str(lint_sandbox),
        "tool_input": {"file_path": str(violating_target)},
    })

    outcome = run_hook_event(
        request=select_harness(payload, "post-edit").request,
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=0.0,
        ports=hook_event_ports,
    )

    assert not outcome.lines
    [warning] = outcome.warnings
    assert (
        warning == "rulepack hook: scan incomplete: ast-grep scan timed out after 300s"
    )


@pytest.mark.usefixtures("_write_violating_target", "_remove_hook_timeout")
def test_stop_drops_a_finding_when_the_vcs_reports_no_changed_line(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    hook_event_ports: HookEventPorts,
) -> None:
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(untracked={violating_target.name}),
    )
    runner = HookRunner(
        event="stop",
        started=0.0,
        ports=replace(
            hook_event_ports, lint=replace(hook_event_ports.lint, vcs=workspace)
        ),
    )
    request = StopInput(directory=lint_sandbox, session_id="", continuation=False)
    touched = runner.report(list(runner.scan(request)))
    assert any("sample-error" in line for line in touched)
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(),
    )
    lint = replace(hook_event_ports.lint, vcs=workspace)
    runner = replace(runner, ports=replace(hook_event_ports, lint=lint))

    report = runner.report(list(runner.scan(request)))

    assert not report


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_scans_nothing_when_no_project_claims_the_edited_file(
    *, lint_sandbox: Path, unscannable_edit: Path, post_edit_runner: HookRunner
) -> None:
    request = PostEditInput(
        directory=lint_sandbox, paths=[unscannable_edit], session_id=""
    )

    assert not list(post_edit_runner.scan(request))


@pytest.mark.usefixtures("_write_violating_target", "_remove_hook_timeout")
def test_post_edit_scans_only_the_edited_file_when_another_file_breaks_a_rule(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    edited = lint_sandbox / "edited.py"
    edited.write_text("value = 1\n", encoding="utf-8")
    request = PostEditInput(directory=lint_sandbox, paths=[edited], session_id="")

    assert not post_edit_runner.report(list(post_edit_runner.scan(request)))


@pytest.mark.usefixtures("_add_violating_subproject", "_remove_hook_timeout")
def test_post_edit_labels_each_project_when_a_patch_edits_two_of_them(
    *, lint_sandbox: Path, post_edit_runner: HookRunner
) -> None:
    paths = [lint_sandbox / "app.py", lint_sandbox / "sub" / "app.py"]
    request = PostEditInput(directory=lint_sandbox, paths=paths, session_id="")

    report = post_edit_runner.report(list(post_edit_runner.scan(request)))

    assert [line.partition(" sample-error")[0] for line in report] == [
        "app.py:3",
        "sub/app.py:3",
    ]


@pytest.mark.usefixtures("_write_violating_target", "_remove_hook_timeout")
def test_stop_scans_nothing_when_it_continues_an_earlier_stop(
    *, lint_sandbox: Path, make_runner: Callable[..., HookRunner]
) -> None:
    request = StopInput(directory=lint_sandbox, session_id="", continuation=True)

    assert not list(make_runner(event="stop").scan(request))


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_stop_skips_pack_loading_when_nothing_is_uncommitted(
    consumer: Path, make_runner: Callable[..., HookRunner]
) -> None:
    """The consumer is unlocked, so loading its packs would fail."""
    request = StopInput(directory=consumer, session_id="", continuation=False)

    scans = list(make_runner(event="stop").scan(request))

    assert scans == [ProjectScan(scan=StepPassed())]


@pytest.mark.usefixtures("_write_javascript_violation", "_remove_hook_timeout")
def test_stop_marks_a_file_unscanned_when_no_rule_applies_to_it(
    *,
    lint_sandbox: Path,
    javascript_rule: Path,
    make_runner: Callable[..., HookRunner],
) -> None:
    request = StopInput(directory=lint_sandbox, session_id="s", continuation=False)
    runner = make_runner(event="stop")
    [with_rule] = runner.scan(request)
    javascript_rule.unlink()

    [without_rule] = runner.scan(request)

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
    user_home: Path,
    finding_factory: type[FindingFactory],
    make_runner: Callable[..., HookRunner],
) -> None:
    if personal:
        write_user_rule(user_home=user_home, rule_id="personal-error")
    findings = [
        finding_factory.build(line=line, severity="error") for line in range(1, 200)
    ]

    report = make_runner(event=event).report([
        ProjectScan(scan=judge_findings(findings))
    ])

    assert f"`{command}`" in report[-1]


def test_hook_config_resolves_when_only_personal_rules_exist(
    *, tmp_path: Path, user_home: Path, lint_ports: LintPorts
) -> None:
    assert resolve_hook_config(tmp_path, ports=lint_ports) is None
    write_user_rule(user_home=user_home, rule_id="personal-error")

    assert resolve_hook_config(tmp_path, ports=lint_ports) is not None


@pytest.mark.usefixtures("_write_violating_target", "_remove_hook_timeout")
def test_run_repeats_findings_when_the_session_has_no_id(
    *, lint_sandbox: Path, violating_target: Path, hook_event_ports: HookEventPorts
) -> None:
    run = partial(
        run_hook_event,
        request=PostEditInput(
            directory=lint_sandbox, paths=[violating_target], session_id=""
        ),
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=0.0,
        ports=hook_event_ports,
    )

    first = run()

    assert first.lines
    assert run() == first


@pytest.mark.usefixtures("_write_violating_target")
def test_run_leaves_history_alone_when_the_time_budget_is_spent(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    sqlite_state_store: SqliteSessionStateStore,
    hook_event_ports: HookEventPorts,
) -> None:
    history = SessionState(files={violating_target.name: {"key:1": 1}})
    with sqlite_state_store.transaction(timeout=0) as states:
        states.save(root=lint_sandbox, session="s", state=history)

    outcome = run_hook_event(
        request=PostEditInput(
            directory=lint_sandbox, paths=[violating_target], session_id="s"
        ),
        event="post-edit",
        report_errors=True,
        min_severity=None,
        started=-math.inf,
        ports=hook_event_ports,
    )

    assert outcome.lines == []
    assert outcome.warnings == [
        "rulepack hook: scan incomplete: timed out (time budget exhausted)"
    ]
    with sqlite_state_store.transaction(timeout=0) as states:
        assert states.load(root=lint_sandbox, session="s") == history


@pytest.mark.usefixtures("_add_violating_subproject", "_remove_hook_timeout")
def test_post_edit_reports_both_projects_when_one_has_an_engine_error(
    *, lint_sandbox: Path, make_runner: Callable[..., HookRunner]
) -> None:
    write_broken_rule(lint_sandbox / "sub")
    paths = [lint_sandbox / "app.py", lint_sandbox / "sub" / "app.py"]
    request = PostEditInput(directory=lint_sandbox, paths=paths, session_id="s")
    # The stop budget leaves room for both projects.
    runner = make_runner(event="stop")

    report = runner.report(list(runner.scan(request)))

    assert any("broken.yml" in line for line in report)
    assert any(line.startswith("app.py:3 sample-error") for line in report)


@pytest.mark.usefixtures("_remove_hook_timeout")
def test_post_edit_scans_from_the_working_directory_when_there_is_no_repository(
    path_consumer: Path, post_edit_runner: HookRunner
) -> None:
    """A path source is read on each run, without a lock."""
    request = PostEditInput(
        directory=path_consumer, paths=[path_consumer / "target.py"], session_id=""
    )

    report = post_edit_runner.report(list(post_edit_runner.scan(request)))

    assert any("sample-error" in line for line in report)


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_scans_nothing_when_the_repository_has_no_config(
    *, lint_sandbox: Path, make_runner: Callable[..., HookRunner]
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()
    request = StopInput(directory=lint_sandbox, session_id="s", continuation=False)

    scans = list(make_runner(event="stop").scan(request))

    assert scans == [ProjectScan(scan=StepPassed())]
