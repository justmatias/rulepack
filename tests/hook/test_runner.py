import json
import math
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import DeadlineExceededError
from rulepack.core.models.hook import PostEditInput, StopInput
from rulepack.core.models.lint import ChangedLines, ChangedSelection
from rulepack.core.ports import RuleEngine, SourceVcs, WorkspaceVcs
from rulepack.hook import run_hook_event
from rulepack.hook.runner import HOOK_TIMEOUT, HookRunner


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    *,
    lint_sandbox: Path,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
    rule_engine: RuleEngine,
) -> None:
    runner = HookRunner(
        event="stop",
        started=-math.inf,
        workspace=workspace_vcs,
        sources=source_vcs,
        engine=rule_engine,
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


@pytest.mark.usefixtures("_spy_on_subprocess", "_freeze_deadline_clock")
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
def test_run_keeps_finished_findings_when_a_later_project_fails(
    *,
    two_project_payload: str,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
    rule_engine: RuleEngine,
) -> None:
    result = run_hook_event(
        payload_text=two_project_payload,
        event="post-edit",
        min_severity=None,
        started=0.0,
        workspace=workspace_vcs,
        sources=source_vcs,
        engine=rule_engine,
    )

    assert result.exit_code == 2
    assert "sample-error" in result.stderr
    [warning] = result.warnings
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
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
    rule_engine: RuleEngine,
) -> None:
    payload = json.dumps({
        "cwd": str(lint_sandbox),
        "tool_input": {"file_path": str(violating_target)},
    })

    result = run_hook_event(
        payload_text=payload,
        event="post-edit",
        min_severity=None,
        started=0.0,
        workspace=workspace_vcs,
        sources=source_vcs,
        engine=rule_engine,
    )

    assert result.exit_code == 0
    [warning] = result.warnings
    assert (
        warning == "rulepack hook: scan incomplete: ast-grep scan timed out after 300s"
    )


@pytest.mark.usefixtures("_write_violating_target", "_remove_hook_timeout")
def test_stop_drops_a_finding_when_the_vcs_reports_no_changed_line(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    source_vcs: SourceVcs,
    rule_engine: RuleEngine,
) -> None:
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(untracked={violating_target.name}),
    )
    runner = HookRunner(
        event="stop",
        started=0.0,
        workspace=workspace,
        sources=source_vcs,
        engine=rule_engine,
    )
    request = StopInput(directory=lint_sandbox, session_id="", continuation=False)
    touched = runner.report(list(runner.scan(request)))
    assert any("sample-error" in line for line in touched)
    workspace = FakeWorkspaceVcs(
        changes=ChangedSelection(files=[violating_target], diff_base=None),
        changed_lines=ChangedLines(),
    )
    runner = replace(runner, workspace=workspace)

    report = runner.report(list(runner.scan(request)))

    assert not report
