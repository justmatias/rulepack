from collections.abc import Callable
from pathlib import Path

from rulepack.engine import Finding
from rulepack.hook import (
    ReconciledFindings,
    SessionState,
    find_session_state_path,
    load_session_state,
    normalize_file_key,
    prune_session_states,
    save_session_state,
)
from rulepack.hook.state import (
    MAX_GROUPS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
)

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
    first = base_finding.model_copy(
        update={"file": "a.py", "column": 1, "end_line": None, "end_column": None}
    )
    second = first.model_copy(update={"line": 2})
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
    assert scan_session(findings=[], files={"b.py"}).state.files.keys() == {"a.py"}
    assert scan_session(findings=[a, b]).new_findings == [b]


def test_reconcile_leaves_findings_undelivered_when_truncated(
    scan_session: Callable[..., ReconciledFindings], three_findings: list[Finding]
) -> None:
    none = scan_session(findings=three_findings, limit=0)
    assert none.new_findings == []
    assert none.state == SessionState()
    assert (
        scan_session(findings=three_findings, limit=2).new_findings
        == three_findings[:2]
    )
    assert scan_session(findings=three_findings).new_findings == three_findings[2:]


def test_reconcile_keeps_one_group_when_messages_differ_only_in_spacing(
    scan_session: Callable[..., ReconciledFindings], base_finding: Finding
) -> None:
    findings = [
        base_finding.model_copy(update={"line": line, "message": "warn" + " " * line})
        for line in range(1, MAX_GROUPS_PER_FILE + 2)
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
    assert len(per_file.state.files["big.py"]) == MAX_GROUPS_PER_FILE
    assert (
        len(scan_session(findings=excess_session_findings).state.files)
        == MAX_TRACKED_FILES
    )


def test_normalize_file_key_resolves_paths_when_relative_or_absolute(
    tmp_path: Path, repo_root: Path
) -> None:
    inside = repo_root / "src" / "app.py"
    outside = tmp_path / "other" / "file.py"

    assert normalize_file_key("src\\app.py", root=repo_root) == "src/app.py"
    assert normalize_file_key(inside, root=repo_root) == "src/app.py"
    assert normalize_file_key(outside, root=repo_root) == outside.resolve().as_posix()


def test_load_session_state_returns_empty_when_file_is_missing_or_invalid(
    tmp_path: Path,
) -> None:
    state_path = tmp_path / f"{STATE_FILE_PREFIX}one.json"
    assert load_session_state(state_path) == SessionState()

    state_path.write_text("{not-valid-json", encoding="utf-8")
    assert load_session_state(state_path) == SessionState()


def test_save_session_state_persists_and_unlinks_when_empty(
    tmp_path: Path, session_state_factory: type[SessionStateFactory]
) -> None:
    state_path = tmp_path / f"{STATE_FILE_PREFIX}one.json"
    state = session_state_factory.build()
    assert state.files

    save_session_state(path=state_path, state=state)
    assert state_path.is_file()
    assert load_session_state(state_path) == state

    save_session_state(path=state_path, state=SessionState())
    assert not state_path.exists()


def test_prune_session_states_keeps_newest_when_limit_exceeded(
    tmp_path: Path, stale_state_files: list[Path]
) -> None:
    prune_session_states(tmp_path, keep=2)
    remaining = sorted(tmp_path.glob(f"{STATE_FILE_PREFIX}*.json"))
    assert remaining == stale_state_files[-2:]


def test_find_session_state_path_differs_when_project_or_session_differs(
    tmp_path: Path,
) -> None:
    project_a = tmp_path / "a"
    project_b = tmp_path / "b"
    assert find_session_state_path(
        root=project_a, session="s1"
    ) != find_session_state_path(root=project_a, session="s2")
    assert find_session_state_path(
        root=project_a, session="s1"
    ) != find_session_state_path(root=project_b, session="s1")
