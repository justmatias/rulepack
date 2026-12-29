from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand, RunScan, parse_findings

from .helpers import ThresholdCase, format_hook_finding, read_stderr_report


@pytest.mark.usefixtures("_write_all_severity_target", "_write_personal_rule")
def test_hook_reports_the_lint_json_findings_when_the_file_is_new(
    *,
    lint_sandbox: Path,
    run_hook: RunCommand,
    scan: RunScan,
    threshold_case: ThresholdCase,
) -> None:
    hook = run_hook(
        repository=lint_sandbox,
        event=threshold_case.event,
        min_severity=threshold_case.min_severity,
        tool_input={"file_path": "target.py"},
    )
    _, report = scan(lint_sandbox, "--personal-rules", "target.py")
    findings = parse_findings(report["scan"])

    expected = sorted(
        format_hook_finding(finding)
        for finding in findings
        if finding.severity in threshold_case.severities
    )
    assert expected
    assert sorted(read_stderr_report(hook).splitlines()) == expected


@pytest.mark.usefixtures("_append_new_violation")
def test_hook_reports_the_changed_lines_findings_when_the_file_already_had_one(
    *, lint_sandbox: Path, run_hook: RunCommand, scan: RunScan, hook_event: str
) -> None:
    changed = ("--changed", "--base-ref", "HEAD")
    _, whole_file = scan(lint_sandbox, *changed)

    hook = run_hook(
        repository=lint_sandbox,
        event=hook_event,
        tool_input={"file_path": "target.py"},
    )
    _, report = scan(lint_sandbox, *changed, "--changed-lines")
    whole_file_findings = parse_findings(whole_file["scan"])
    changed_findings = parse_findings(report["scan"])

    assert [finding.line for finding in whole_file_findings] == [3, 8]
    assert [finding.line for finding in changed_findings] == [8]
    assert read_stderr_report(hook).splitlines() == [
        format_hook_finding(finding) for finding in changed_findings
    ]
