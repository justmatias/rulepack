from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.sessions.fake import FakeSessionStateStore
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.hook.history import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    FindingsReporter,
)
from rulepack.core.models.hook import SessionScope, TrackedScan
from rulepack.core.models.lint import Finding, judge_findings

from .helpers import SessionScan, list_lines, measure_budget


def test_report_shows_only_new_findings_when_the_set_changes(
    scan_session: Callable[..., SessionScan], three_findings: list[Finding]
) -> None:
    a, b, c = three_findings
    assert scan_session(findings=[a, b]).lines == list_lines(a, b)
    assert scan_session(findings=[a, b, c]).lines == list_lines(c)
    assert scan_session(findings=[a, c]).lines == []
    assert scan_session(findings=[a, b, c]).lines == list_lines(b)


def test_report_shows_an_earlier_match_when_it_is_inserted(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., SessionScan],
) -> None:
    fake_projects.files[project_root / "a.py"] = "first()\nsecond()\n"
    first = base_finding.model_copy(update={"file": "a.py"})
    second = first.model_copy(update={"line": 2, "end_line": 2})
    assert scan_session(findings=[second]).lines == list_lines(second)
    assert scan_session(findings=[first, second]).lines == list_lines(first)


def test_report_shows_one_match_when_one_of_two_on_a_line_changes(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., SessionScan],
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "a(); a()"
    first = base_finding.model_copy(
        update={"file": "a.py", "column": 1, "end_line": 1, "end_column": 4}
    )
    second = first.model_copy(update={"column": 6, "end_column": 9})
    assert scan_session(findings=[first, second]).lines == list_lines(first, second)
    fake_projects.files[source] = "b(); a()"
    assert scan_session(findings=[first, second]).lines == list_lines(first)


def test_report_is_empty_when_only_the_text_after_a_finding_changes(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., SessionScan],
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "a(); b(); c()"
    finding = base_finding.model_copy(
        update={"file": "a.py", "column": 6, "end_column": 9}
    )
    assert scan_session(findings=[finding]).lines == list_lines(finding)
    fake_projects.files[source] = "a(); b(); d()"
    assert scan_session(findings=[finding]).lines == []


def test_report_is_empty_when_a_finding_only_shifts_lines(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    assert scan_session(findings=[base_finding]).lines == list_lines(base_finding)
    shifted = base_finding.model_copy(update={"line": 15})
    assert scan_session(findings=[shifted]).lines == []


def test_report_tracks_identical_findings_when_ten_persist_across_eight_edits(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    ten = [base_finding.model_copy(update={"line": index}) for index in range(1, 11)]
    assert scan_session(findings=ten).lines == list_lines(*ten)
    for _ in range(7):
        assert scan_session(findings=ten).lines == []
    assert scan_session(findings=ten[:4] + ten[5:]).lines == []
    assert scan_session(findings=ten).lines == list_lines(ten[4])


def test_history_keeps_unscanned_files_when_the_scan_is_partial(
    scan_session: Callable[..., SessionScan],
    two_file_findings: tuple[Finding, Finding],
) -> None:
    a, b = two_file_findings
    assert scan_session(findings=[a], files={"a.py"}).lines == list_lines(a)
    assert scan_session(findings=[b], files={"b.py"}).lines == list_lines(b)
    assert scan_session(findings=[], files={"b.py"}).state.files.keys() == {"a.py"}
    assert scan_session(findings=[a, b]).lines == list_lines(b)


def test_history_keeps_one_group_when_messages_differ_only_in_spacing(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    findings = [
        base_finding.model_copy(update={"line": line, "message": "warn" + " " * line})
        for line in range(1, MAX_DISPLAY_GROUPS_PER_FILE + 2)
    ]
    assert len(scan_session(findings=findings).lines) == len(findings)
    assert scan_session(findings=findings).lines == []


def test_history_bounds_the_groups_per_file_when_the_limit_is_exceeded(
    *,
    scan_session: Callable[..., SessionScan],
    excess_file_findings: list[Finding],
) -> None:
    scan = scan_session(findings=excess_file_findings)

    assert len(scan.state.files["big.py"]) == MAX_DISPLAY_GROUPS_PER_FILE


def test_history_bounds_the_tracked_files_when_the_limit_is_exceeded(
    *,
    scan_session: Callable[..., SessionScan],
    excess_session_findings: list[Finding],
) -> None:
    scan = scan_session(findings=excess_session_findings)

    assert len(scan.state.files) == MAX_TRACKED_FILES


def test_history_keeps_the_reported_copy_when_an_identical_new_one_is_omitted(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    path = base_finding.file
    copies = [base_finding, base_finding]
    initial = scan_session(findings=[base_finding])
    assert list(initial.state.files[path].values()) == [1]

    with_duplicate = scan_session(findings=copies, budget=0)
    assert "1 more omitted" in with_duplicate.lines[0]
    assert list(with_duplicate.state.files[path].values()) == [1]

    shown = scan_session(findings=copies)
    assert shown.lines == list_lines(base_finding)
    assert list(shown.state.files[path].values()) == [2]


@pytest.mark.usefixtures("_change_each_source_once_it_is_read")
def test_history_keeps_the_scanned_text_when_the_source_changes_before_saving(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., SessionScan],
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "first()\n"
    finding = base_finding.model_copy(
        update={"file": "a.py", "line": 1, "column": 1, "end_line": 1, "end_column": 8}
    )
    assert scan_session(findings=[finding]).lines == list_lines(finding)
    assert fake_projects.files[source] == "changed()\n"

    fake_projects.files[source] = "first()\n"
    assert scan_session(findings=[finding]).lines == []


def test_history_keeps_the_shifted_line_when_a_new_finding_is_omitted(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    shifted = base_finding.model_copy(update={"line": 15})
    extra = base_finding.model_copy(update={"line": 20, "rule": "rule-extra"})
    assert scan_session(findings=[base_finding]).lines == list_lines(base_finding)

    scan = scan_session(findings=[shifted, extra], budget=0)

    [stored_key] = scan.state.files[base_finding.file]
    assert stored_key.endswith(":15")
    assert scan_session(findings=[shifted, extra]).lines == list_lines(extra)


def test_history_counts_only_shown_findings_when_the_limit_is_exceeded(
    scan_session: Callable[..., SessionScan],
    excess_file_findings: list[Finding],
) -> None:
    budget = measure_budget(
        findings=excess_file_findings, shown=MAX_DISPLAY_GROUPS_PER_FILE
    )
    scan = scan_session(findings=excess_file_findings, budget=budget)
    assert len(scan.lines) == MAX_DISPLAY_GROUPS_PER_FILE + 1
    assert len(scan.state.files["big.py"]) == MAX_DISPLAY_GROUPS_PER_FILE

    later = scan_session(findings=excess_file_findings)

    assert later.lines == list_lines(
        *excess_file_findings[MAX_DISPLAY_GROUPS_PER_FILE:]
    )


def test_history_keeps_the_shown_finding_when_another_of_its_rule_is_omitted(
    scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    # The omission footer is shorter than a line with this path.
    first = base_finding.model_copy(update={"file": "nested/" * 20 + "a.py"})
    second = first.model_copy(update={"line": 2})
    budget = measure_budget(findings=[first, second], shown=1)
    scan = scan_session(findings=[first, second], budget=budget)
    assert scan.lines[:-1] == list_lines(first)

    later = scan_session(findings=[first, second])

    assert later.lines == list_lines(second)


def test_reporter_reports_a_finding_once_when_the_session_repeats_it(
    *,
    project_root: Path,
    base_finding: Finding,
    fake_projects: FakeProjectStore,
    fake_state_store: FakeSessionStateStore,
    findings_reporter: FindingsReporter,
) -> None:
    scan = TrackedScan(
        scan=judge_findings([base_finding]),
        scope=SessionScope(
            session="s", root=project_root, scanned_files={base_finding.file}
        ),
    )
    with fake_state_store.transaction(timeout=0) as states:
        assert not states.load(root=project_root, session="s").files

    first = findings_reporter.report([scan], projects=fake_projects).lines

    assert first
    with fake_state_store.transaction(timeout=0) as states:
        assert states.load(root=project_root, session="s").files
    assert not findings_reporter.report([scan], projects=fake_projects).lines

    clean = TrackedScan(
        scan=judge_findings([]),
        scope=SessionScope(
            session="s", root=project_root, scanned_files={base_finding.file}
        ),
    )
    assert not findings_reporter.report([clean], projects=fake_projects).lines
    with fake_state_store.transaction(timeout=0) as states:
        assert not states.load(root=project_root, session="s").files


def test_history_keeps_a_filtered_finding_only_when_it_was_already_reported(
    *, scan_session: Callable[..., SessionScan], base_finding: Finding
) -> None:
    never_reported = scan_session(findings=[base_finding], min_severity="error")
    assert never_reported.lines == []
    assert never_reported.state.files == {}

    reported = scan_session(findings=[base_finding]).state
    assert reported.files
    filtered = scan_session(findings=[base_finding], min_severity="error").state

    assert filtered == reported


def test_reporter_delivers_omitted_findings_later_when_two_projects_overflow(
    *,
    fake_projects: FakeProjectStore,
    findings_reporter: FindingsReporter,
    two_project_scans: list[TrackedScan],
) -> None:
    *first, first_footer = findings_reporter.report(
        list(two_project_scans), projects=fake_projects
    ).lines
    *second, second_footer = findings_reporter.report(
        list(two_project_scans), projects=fake_projects
    ).lines

    assert not set(first) & set(second)
    omitted_first = int(first_footer.split()[1])
    assert len(second) + int(second_footer.split()[1]) == omitted_first


def test_reporter_holds_one_transaction_when_it_loads_and_saves_history(
    *,
    fake_projects: FakeProjectStore,
    fake_state_store: FakeSessionStateStore,
    findings_reporter: FindingsReporter,
    two_project_scans: list[TrackedScan],
) -> None:
    findings_reporter.report(list(two_project_scans), projects=fake_projects)

    assert fake_state_store.events == ["open", "load", "load", "save", "save", "close"]
