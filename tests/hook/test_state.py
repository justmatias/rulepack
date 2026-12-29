import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.models.hook import SessionState
from rulepack.core.models.lint import Finding
from rulepack.hook.state import (
    MAX_DISPLAY_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
    ReconciledFindings,
    SessionLockError,
    load_session_state,
    locate_session_state_path,
    lock_session_states,
    reconcile_session_state,
    save_session_state,
)
from tests.helpers import PROJECT_STORE

from .conftest import SessionStateFactory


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
    tmp_path: Path,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    source = tmp_path / "a.py"
    source.write_text("first()\nsecond()\n", encoding="utf-8")
    first = base_finding.model_copy(update={"file": "a.py"})
    second = first.model_copy(update={"line": 2, "end_line": 2})
    assert scan_session(findings=[second]).new_findings == [second]
    assert scan_session(findings=[first, second]).new_findings == [first]


def test_reconcile_distinguishes_matches_when_one_changes_on_the_same_line(
    *,
    tmp_path: Path,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    source = tmp_path / "a.py"
    source.write_text("a(); a()", encoding="utf-8")
    first = base_finding.model_copy(
        update={"file": "a.py", "column": 1, "end_line": 1, "end_column": 4}
    )
    second = first.model_copy(update={"column": 6, "end_column": 9})
    assert scan_session(findings=[first, second]).new_findings == [first, second]
    source.write_text("b(); a()", encoding="utf-8")
    assert scan_session(findings=[first, second]).new_findings == [first]


def test_reconcile_suppresses_finding_when_text_after_its_end_changes(
    *,
    tmp_path: Path,
    base_finding: Finding,
    scan_session: Callable[..., ReconciledFindings],
) -> None:
    source = tmp_path / "a.py"
    source.write_text("a(); b(); c()", encoding="utf-8")
    finding = base_finding.model_copy(
        update={"file": "a.py", "column": 6, "end_column": 9}
    )
    assert scan_session(findings=[finding]).new_findings == [finding]
    source.write_text("a(); b(); d()", encoding="utf-8")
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
    assert scan_session(findings=[], files={"b.py"}).finalize([]).files.keys() == {
        "a.py"
    }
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
    assert len(per_file.finalize([]).files["big.py"]) == MAX_DISPLAY_GROUPS_PER_FILE
    assert (
        len(scan_session(findings=excess_session_findings).finalize([]).files)
        == MAX_TRACKED_FILES
    )


def test_finalize_retains_reported_copy_when_identical_new_copy_is_omitted(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    path = base_finding.file
    copies = [base_finding, base_finding]
    initial = scan_session(findings=[base_finding])
    assert list(initial.finalize([]).files[path].values()) == [1]

    with_duplicate = scan_session(findings=copies, omitted=[base_finding])
    assert with_duplicate.new_findings == [base_finding]
    after_omission = with_duplicate.finalize([base_finding])
    assert list(after_omission.files[path].values()) == [1]

    shown = scan_session(findings=copies)
    assert shown.new_findings == [base_finding]
    assert list(shown.finalize([]).files[path].values()) == [2]


def test_finalize_preserves_original_key_when_source_changes_before_saving(
    tmp_path: Path, base_finding: Finding
) -> None:
    source = tmp_path / "a.py"
    source.write_text("first()\n", encoding="utf-8")
    finding = base_finding.model_copy(
        update={"file": "a.py", "line": 1, "column": 1, "end_line": 1, "end_column": 8}
    )

    reconciled = reconcile_session_state(
        state=SessionState(),
        findings=[finding],
        root=tmp_path,
        scanned_files={"a.py"},
        min_severity="hint",
        projects=PROJECT_STORE,
    )
    assert reconciled.new_findings == [finding]
    source.write_text("changed()\n", encoding="utf-8")
    state = reconciled.finalize([])

    assert reconcile_session_state(
        state=state,
        findings=[finding],
        root=tmp_path,
        scanned_files={"a.py"},
        min_severity="hint",
        projects=PROJECT_STORE,
    ).new_findings == [finding]
    source.write_text("first()\n", encoding="utf-8")
    assert (
        reconcile_session_state(
            state=state,
            findings=[finding],
            root=tmp_path,
            scanned_files={"a.py"},
            min_severity="hint",
            projects=PROJECT_STORE,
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
    stored_keys = list(reconciled.finalize([extra]).files[base_finding.file])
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
    stored = reconciled.finalize(omitted).files["big.py"]
    assert len(stored) == MAX_DISPLAY_GROUPS_PER_FILE
    assert scan_session(findings=excess_file_findings).new_findings == omitted


def test_load_session_state_returns_empty_when_file_is_missing_or_invalid(
    tmp_path: Path,
) -> None:
    state_path = tmp_path / f"{STATE_FILE_PREFIX}one.json"
    assert load_session_state(state_path) == SessionState()

    state_path.write_text("{not-valid-json", encoding="utf-8")
    assert load_session_state(state_path) == SessionState()

    state_path.write_bytes(b'{"files": {"a.py": {}}}\xff')
    assert load_session_state(state_path) == SessionState()

    state_path.write_text('{"files": {"a.py": {"key:1": 0}}}', encoding="utf-8")
    assert load_session_state(state_path) == SessionState()


def test_save_session_state_persists_and_unlinks_when_empty(
    tmp_path: Path, session_state_factory: type[SessionStateFactory]
) -> None:
    state_path = tmp_path / f"{STATE_FILE_PREFIX}one.json"
    state = session_state_factory.build()
    assert state.files

    save_session_state(state=state, path=state_path)
    assert state_path.is_file()
    assert load_session_state(state_path) == state

    save_session_state(state=SessionState(), path=state_path)
    assert not state_path.exists()


def test_load_session_state_keeps_history_when_file_has_edited_files(
    tmp_path: Path,
) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        '{"files":{"a.py":{"key:1":1}},"edited_files":["a.py"]}', encoding="utf-8"
    )

    assert load_session_state(state_path).files == {"a.py": {"key:1": 1}}


def test_finalize_keeps_delivered_findings_when_one_of_their_rule_is_omitted(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    second = base_finding.model_copy(update={"line": 2})
    first = scan_session(findings=[base_finding, second], omitted=[second])
    assert first.new_findings == [base_finding, second]

    later = scan_session(findings=[base_finding, second])

    assert later.new_findings == [second]


def test_lock_session_states_raises_when_another_connection_is_writing(
    tmp_path: Path, session_lock_holder: sqlite3.Connection
) -> None:
    assert session_lock_holder.in_transaction

    with (
        pytest.raises(SessionLockError, match="database is locked"),
        lock_session_states(tmp_path, timeout=0),
    ):
        pytest.fail("acquired a lock that another connection holds")

    session_lock_holder.rollback()
    with lock_session_states(tmp_path, timeout=0):
        assert not session_lock_holder.in_transaction


def test_locate_session_state_path_differs_when_project_or_session_differs(
    tmp_path: Path,
) -> None:
    project_a = tmp_path / "a"
    project_b = tmp_path / "b"
    assert locate_session_state_path(
        root=project_a, session="s1"
    ) != locate_session_state_path(root=project_a, session="s2")
    assert locate_session_state_path(
        root=project_a, session="s1"
    ) != locate_session_state_path(root=project_b, session="s1")
