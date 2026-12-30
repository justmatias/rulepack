from collections.abc import Callable
from functools import partial
from pathlib import Path

from rulepack.adapters.sessions.fake import FakeSessionStateStore
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.hook.history import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    FindingsReporter,
    ReconciledFindings,
    finalize_session_state,
    reconcile_session_state,
)
from rulepack.core.models.hook import SessionScope, SessionState, TrackedScan
from rulepack.core.models.lint import Finding, judge_findings


def test_reconcile_emits_only_new_findings_when_the_set_changes(
    scan_session: Callable[..., ReconciledFindings], three_findings: list[Finding]
) -> None:
    a, b, c = three_findings
    assert scan_session(findings=[a, b]).new_findings == [a, b]
    assert scan_session(findings=[a, b, c]).new_findings == [c]
    assert scan_session(findings=[a, c]).new_findings == []
    assert scan_session(findings=[a, b, c]).new_findings == [b]


def test_reconcile_reports_earlier_match_when_inserted(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    fake_projects.files[project_root / "a.py"] = "first()\nsecond()\n"
    first = base_finding.model_copy(update={"file": "a.py"})
    second = first.model_copy(update={"line": 2, "end_line": 2})
    assert scan_session(findings=[second]).new_findings == [second]
    assert scan_session(findings=[first, second]).new_findings == [first]


def test_reconcile_distinguishes_matches_when_one_changes_on_the_same_line(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "a(); a()"
    first = base_finding.model_copy(
        update={"file": "a.py", "column": 1, "end_line": 1, "end_column": 4}
    )
    second = first.model_copy(update={"column": 6, "end_column": 9})
    assert scan_session(findings=[first, second]).new_findings == [first, second]
    fake_projects.files[source] = "b(); a()"
    assert scan_session(findings=[first, second]).new_findings == [first]


def test_reconcile_suppresses_finding_when_text_after_its_end_changes(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "a(); b(); c()"
    finding = base_finding.model_copy(
        update={"file": "a.py", "column": 6, "end_column": 9}
    )
    assert scan_session(findings=[finding]).new_findings == [finding]
    fake_projects.files[source] = "a(); b(); d()"
    assert scan_session(findings=[finding]).new_findings == []


def test_reconcile_suppresses_finding_when_lines_shift(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    assert scan_session(findings=[base_finding]).new_findings == [base_finding]
    shifted = base_finding.model_copy(update={"line": 15})
    assert scan_session(findings=[shifted]).new_findings == []


def test_reconcile_tracks_identical_occurrences_when_ten_findings_persist_across_eight_edits(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    ten = [base_finding.model_copy(update={"line": index}) for index in range(1, 11)]
    assert scan_session(findings=ten).new_findings == ten
    for _ in range(7):
        assert scan_session(findings=ten).new_findings == []
    assert scan_session(findings=ten[:4] + ten[5:]).new_findings == []
    assert scan_session(findings=ten).new_findings == [ten[4]]


def test_reconcile_preserves_unscanned_files_when_scan_is_partial(
    scan_session: Callable[..., ReconciledFindings],
    two_file_findings: tuple[Finding, Finding],
) -> None:
    a, b = two_file_findings
    assert scan_session(findings=[a], files={"a.py"}).new_findings == [a]
    assert scan_session(findings=[b], files={"b.py"}).new_findings == [b]
    assert finalize_session_state(
        scan_session(findings=[], files={"b.py"}), omitted=[]
    ).files.keys() == {"a.py"}
    assert scan_session(findings=[a, b]).new_findings == [b]


def test_reconcile_keeps_one_group_when_messages_differ_only_in_spacing(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    findings = [
        base_finding.model_copy(update={"line": line, "message": "warn" + " " * line})
        for line in range(1, MAX_DISPLAY_GROUPS_PER_FILE + 2)
    ]
    assert len(scan_session(findings=findings).new_findings) == len(findings)
    assert scan_session(findings=findings).new_findings == []


def test_reconcile_bounds_state_when_limits_are_exceeded(
    *,
    scan_session: Callable[..., ReconciledFindings],
    excess_file_findings: list[Finding],
    excess_session_findings: list[Finding],
) -> None:
    per_file = scan_session(findings=excess_file_findings)
    assert (
        len(finalize_session_state(per_file, omitted=[]).files["big.py"])
        == MAX_DISPLAY_GROUPS_PER_FILE
    )
    assert (
        len(
            finalize_session_state(
                scan_session(findings=excess_session_findings), omitted=[]
            ).files
        )
        == MAX_TRACKED_FILES
    )


def test_finalize_retains_reported_copy_when_identical_new_copy_is_omitted(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    path = base_finding.file
    copies = [base_finding, base_finding]
    initial = scan_session(findings=[base_finding])
    assert list(finalize_session_state(initial, omitted=[]).files[path].values()) == [1]

    with_duplicate = scan_session(findings=copies, omitted=[base_finding])
    assert with_duplicate.new_findings == [base_finding]
    after_omission = finalize_session_state(with_duplicate, omitted=[base_finding])
    assert list(after_omission.files[path].values()) == [1]

    shown = scan_session(findings=copies)
    assert shown.new_findings == [base_finding]
    assert list(finalize_session_state(shown, omitted=[]).files[path].values()) == [2]


def test_finalize_preserves_original_key_when_source_changes_before_saving(
    *, project_root: Path, fake_projects: FakeProjectStore, base_finding: Finding
) -> None:
    source = project_root / "a.py"
    fake_projects.files[source] = "first()\n"
    finding = base_finding.model_copy(
        update={"file": "a.py", "line": 1, "column": 1, "end_line": 1, "end_column": 8}
    )
    scope = SessionScope(session="s", root=project_root, scanned_files={"a.py"})

    reconciled = reconcile_session_state(
        state=SessionState(),
        findings=[finding],
        scope=scope,
        min_severity="hint",
        read_lines=fake_projects.read_source_lines,
    )
    assert reconciled.new_findings == [finding]
    fake_projects.files[source] = "changed()\n"
    state = finalize_session_state(reconciled, omitted=[])

    assert reconcile_session_state(
        state=state,
        findings=[finding],
        scope=scope,
        min_severity="hint",
        read_lines=fake_projects.read_source_lines,
    ).new_findings == [finding]
    fake_projects.files[source] = "first()\n"
    assert (
        reconcile_session_state(
            state=state,
            findings=[finding],
            scope=scope,
            min_severity="hint",
            read_lines=fake_projects.read_source_lines,
        ).new_findings
        == []
    )


def test_finalize_preserves_shifted_line_when_new_finding_is_omitted(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    shifted = base_finding.model_copy(update={"line": 15})
    extra = base_finding.model_copy(update={"line": 20, "rule": "rule-extra"})
    initial = scan_session(findings=[base_finding])
    assert initial.new_findings == [base_finding]

    reconciled = scan_session(findings=[shifted, extra], omitted=[extra])
    assert reconciled.new_findings == [extra]
    stored_keys = list(
        finalize_session_state(reconciled, omitted=[extra]).files[base_finding.file]
    )
    assert len(stored_keys) == 1
    assert stored_keys[0].endswith(":15")
    assert scan_session(findings=[shifted, extra]).new_findings == [extra]


def test_finalize_applies_capacity_limits_when_omitted_findings_are_excluded(
    scan_session: Callable[..., ReconciledFindings],
    excess_file_findings: list[Finding],
) -> None:
    omitted = excess_file_findings[MAX_DISPLAY_GROUPS_PER_FILE:]
    reconciled = scan_session(findings=excess_file_findings, omitted=omitted)
    assert reconciled.new_findings == excess_file_findings
    stored = finalize_session_state(reconciled, omitted=omitted).files["big.py"]
    assert len(stored) == MAX_DISPLAY_GROUPS_PER_FILE
    assert scan_session(findings=excess_file_findings).new_findings == omitted


def test_finalize_keeps_delivered_findings_when_one_of_their_rule_is_omitted(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    second = base_finding.model_copy(update={"line": 2})
    first = scan_session(findings=[base_finding, second], omitted=[second])
    assert first.new_findings == [base_finding, second]

    later = scan_session(findings=[base_finding, second])

    assert later.new_findings == [second]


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

    first = findings_reporter.report([scan], projects=fake_projects)

    assert first
    with fake_state_store.transaction(timeout=0) as states:
        assert states.load(root=project_root, session="s").files
    assert not findings_reporter.report([scan], projects=fake_projects)

    clean = TrackedScan(
        scan=judge_findings([]),
        scope=SessionScope(
            session="s", root=project_root, scanned_files={base_finding.file}
        ),
    )
    assert not findings_reporter.report([clean], projects=fake_projects)
    with fake_state_store.transaction(timeout=0) as states:
        assert not states.load(root=project_root, session="s").files


def test_reconcile_records_a_filtered_finding_only_when_it_was_already_reported(
    *, project_root: Path, fake_projects: FakeProjectStore, base_finding: Finding
) -> None:
    reconcile = partial(
        reconcile_session_state,
        findings=[base_finding],
        scope=SessionScope(
            session="s", root=project_root, scanned_files={base_finding.file}
        ),
        read_lines=fake_projects.read_source_lines,
    )
    never_reported = reconcile(state=SessionState(), min_severity="error")
    assert never_reported.new_findings == []
    assert finalize_session_state(never_reported, omitted=[]).files == {}

    reported = finalize_session_state(
        reconcile(state=SessionState(), min_severity="hint"), omitted=[]
    )
    filtered = finalize_session_state(
        reconcile(state=reported, min_severity="error"), omitted=[]
    )

    assert filtered == reported


def test_reporter_delivers_omitted_findings_later_when_two_projects_overflow(
    *,
    fake_projects: FakeProjectStore,
    findings_reporter: FindingsReporter,
    two_project_scans: list[TrackedScan],
) -> None:
    *first, first_footer = findings_reporter.report(
        list(two_project_scans), projects=fake_projects
    )
    *second, second_footer = findings_reporter.report(
        list(two_project_scans), projects=fake_projects
    )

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
