import pytest

from tests.e2e.helpers import parse_findings

from .helpers import HookProject, ThresholdCase, format_hook_finding, read_stderr_report


@pytest.mark.usefixtures("_write_personal_rule")
def test_hook_reports_the_lint_json_findings_when_the_file_is_new(
    *,
    hook_project: HookProject,
    bare_except_source: str,
    threshold_case: ThresholdCase,
) -> None:
    hook_project.write_rule(
        "id: sample-info\n"
        "language: Python\n"
        "severity: info\n"
        "message: Sample info check\n"
        "note: Info note\n"
        "rule:\n"
        "  pattern: info_call($ARG)\n",
        name="sample-info.yml",
    )
    hook_project.write_rule(
        "id: sample-hint\n"
        "language: Python\n"
        "severity: hint\n"
        "message: Sample hint check\n"
        "note: Hint note\n"
        "rule:\n"
        "  pattern: hint_call($ARG)\n",
        name="sample-hint.yml",
    )
    hook_project.write_text(
        "target.py", bare_except_source + "print(1)\ninfo_call(1)\nhint_call(1)\n"
    )

    hook = hook_project.hook(
        event=threshold_case.event,
        min_severity=threshold_case.min_severity,
        tool_input={"file_path": "target.py"},
    )
    _, report = hook_project.lint("--personal-rules", "target.py")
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
    hook_project: HookProject, hook_event: str
) -> None:
    changed = ("--changed", "--base-ref", "HEAD")
    _, whole_file = hook_project.lint(*changed)

    hook = hook_project.hook(event=hook_event, tool_input={"file_path": "target.py"})
    _, report = hook_project.lint(*changed, "--changed-lines")
    whole_file_findings = parse_findings(whole_file["scan"])
    changed_findings = parse_findings(report["scan"])

    assert [finding.line for finding in whole_file_findings] == [3, 8]
    assert [finding.line for finding in changed_findings] == [8]
    assert read_stderr_report(hook).splitlines() == [
        format_hook_finding(finding) for finding in changed_findings
    ]
