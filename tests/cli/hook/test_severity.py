import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from rulepack.lint import StepResult
from tests.helpers import init_git_repository, write_user_rule

from .helpers import QUIET, ThresholdCase, format_hook_finding, read_stderr_report


@pytest.mark.usefixtures("_write_all_severity_target")
def test_post_edit_reports_only_errors_when_file_has_mixed_severities(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit()

    assert result.returncode == 2
    assert "sample-error" in result.stderr
    assert "sample-warning" not in result.stderr
    assert "sample-info" not in result.stderr
    assert "sample-hint" not in result.stderr


@pytest.mark.usefixtures("_write_all_severity_target")
def test_stop_reports_errors_and_warnings_when_file_has_mixed_severities(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="mixed")

    assert result.returncode == 2
    assert "sample-error" in result.stderr
    assert "sample-warning" in result.stderr
    assert "sample-info" not in result.stderr
    assert "sample-hint" not in result.stderr


@pytest.mark.usefixtures("_write_repeated_warning_target")
def test_post_edit_defers_warnings_to_stop_when_no_error_matches(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    post_edit = run_post_edit()
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="defer")

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "sample-warning" in stop.stderr


@pytest.mark.usefixtures("_write_low_severity_target")
def test_hooks_stay_silent_while_lint_fails_when_only_low_severities_match(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
        session_id="low",
    )
    stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="low",
    )
    lint = run_rulepack("lint", "--json", "target.py", working_directory=lint_sandbox)

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
    assert lint.returncode == 1
    assert "sample-info" in lint.stdout
    assert "sample-hint" in lint.stdout


@pytest.mark.usefixtures("_write_all_severity_target")
def test_min_severity_flag_retains_full_feedback_when_set_to_hint(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="hint",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(
        repository=lint_sandbox, event="stop", min_severity="hint", session_id="full"
    )

    for result in (post_edit, stop):
        assert result.returncode == 2
        assert "sample-error" in result.stderr
        assert "sample-warning" in result.stderr
        assert "sample-info" in result.stderr
        assert "sample-hint" in result.stderr


def test_pack_severity_override_defers_rule_when_downgraded_to_warning(
    *,
    path_consumer: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8")
        + '\n[pack_overrides.severity]\nsample-error = "warning"\n',
        encoding="utf-8",
    )
    init_git_repository(path_consumer)
    (path_consumer / "target.py").write_text(bare_except_source, encoding="utf-8")

    post_edit = run_hook(
        repository=path_consumer,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(repository=path_consumer, event="stop", session_id="override")

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "sample-error" in stop.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_personal_rules_follow_hook_thresholds_when_project_has_no_config(
    *,
    lint_sandbox: Path,
    user_home: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    for severity in ("warning", "hint"):
        write_user_rule(
            user_home=user_home,
            rule_id=f"personal-{severity}",
            severity=severity,
        )
    (lint_sandbox / ".rulepack.toml").unlink()
    shutil.rmtree(lint_sandbox / "lint")

    post_edit = run_post_edit()
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="personal")
    full_stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="personal",
        min_severity="hint",
    )

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "personal-warning" in stop.stderr
    assert "personal-hint" not in stop.stderr
    assert full_stop.returncode == 2
    assert "personal-hint" in full_stop.stderr
    assert "personal-warning" not in full_stop.stderr


@pytest.mark.usefixtures("_write_all_severity_target", "_write_personal_rule")
def test_hook_reports_the_lint_json_findings_when_the_file_is_new(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    scan: Callable[..., tuple[int, dict[str, Any]]],
    threshold_case: ThresholdCase,
) -> None:
    hook = run_hook(
        repository=lint_sandbox,
        event=threshold_case.event,
        min_severity=threshold_case.min_severity,
        tool_input={"file_path": "target.py"},
    )
    _, report = scan(lint_sandbox, "--personal-rules", "target.py")
    findings = StepResult.model_validate(report["scan"]).findings

    expected = sorted(
        format_hook_finding(finding)
        for finding in findings
        if finding.severity in threshold_case.severities
    )
    assert expected
    assert sorted(read_stderr_report(hook).splitlines()) == expected


@pytest.mark.usefixtures("_append_new_violation")
def test_hook_reports_the_changed_lines_findings_when_the_file_already_had_one(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    scan: Callable[..., tuple[int, dict[str, Any]]],
    hook_event: str,
) -> None:
    changed = ("--changed", "--base-ref", "HEAD")
    _, whole_file = scan(lint_sandbox, *changed)

    hook = run_hook(
        repository=lint_sandbox,
        event=hook_event,
        tool_input={"file_path": "target.py"},
    )
    _, report = scan(lint_sandbox, *changed, "--changed-lines")
    whole_file_findings = StepResult.model_validate(whole_file["scan"]).findings
    changed_findings = StepResult.model_validate(report["scan"]).findings

    assert [finding.line for finding in whole_file_findings] == [3, 8]
    assert [finding.line for finding in changed_findings] == [8]
    assert read_stderr_report(hook).splitlines() == [
        format_hook_finding(finding) for finding in changed_findings
    ]
