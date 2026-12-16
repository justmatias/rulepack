from pathlib import Path

from rulepack.engine import Finding
from rulepack.hook import (
    SessionState,
    find_session_state_path,
    load_session_state,
    normalize_file_key,
    prune_session_states,
    reconcile_findings,
    save_session_state,
)
from rulepack.hook.state import (
    MAX_FINDINGS_PER_FILE,
    MAX_TRACKED_FILES,
    STATE_FILE_PREFIX,
)

from .conftest import SessionStateFactory


def test_reconcile_emits_only_new_findings_when_findings_change_across_edits(
    *, tmp_path: Path, three_findings: list[Finding], scanned_service_file: set[str]
) -> None:
    finding_a, finding_b, finding_c = three_findings

    step_1 = reconcile_findings(
        state=SessionState(),
        findings=[finding_a, finding_b],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    step_2 = reconcile_findings(
        state=step_1.state,
        findings=[finding_a, finding_b, finding_c],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    step_3 = reconcile_findings(
        state=step_2.state,
        findings=[finding_a, finding_c],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    step_4 = reconcile_findings(
        state=step_3.state,
        findings=[finding_a, finding_b, finding_c],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    stop = reconcile_findings(
        state=step_4.state,
        findings=[finding_a, finding_b, finding_c],
        root=tmp_path,
        scanned_files=None,
    )

    assert [f.rule for f in step_1.new_findings] == ["rule-a", "rule-b"]
    assert [f.rule for f in step_2.new_findings] == ["rule-c"]
    assert step_3.new_findings == []
    assert [f.rule for f in step_4.new_findings] == ["rule-b"]
    assert stop.new_findings == []


def test_reconcile_suppresses_finding_when_lines_shift(
    *, tmp_path: Path, base_finding: Finding, scanned_service_file: set[str]
) -> None:
    first = reconcile_findings(
        state=SessionState(),
        findings=[base_finding],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    shifted = reconcile_findings(
        state=first.state,
        findings=[base_finding.model_copy(update={"line": 15})],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )

    assert len(first.new_findings) == 1
    assert shifted.new_findings == []


def test_reconcile_tracks_occurrences_when_findings_are_identical(
    *, tmp_path: Path, base_finding: Finding, scanned_service_file: set[str]
) -> None:
    second_occurrence = base_finding.model_copy(update={"line": 2})
    third_occurrence = base_finding.model_copy(update={"line": 3})

    initial = reconcile_findings(
        state=SessionState(),
        findings=[base_finding, second_occurrence],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    fixed_one = reconcile_findings(
        state=initial.state,
        findings=[second_occurrence],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    reintroduced = reconcile_findings(
        state=fixed_one.state,
        findings=[second_occurrence, third_occurrence],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )

    assert len(initial.new_findings) == 2
    assert fixed_one.new_findings == []
    assert reintroduced.new_findings == [third_occurrence]


def test_reconcile_suppresses_seven_repeats_when_ten_findings_persist_across_eight_edits(
    *, tmp_path: Path, base_finding: Finding, scanned_service_file: set[str]
) -> None:
    ten_findings = [
        base_finding.model_copy(update={"line": index}) for index in range(1, 11)
    ]
    state = SessionState()
    emitted_counts: list[int] = []
    for _ in range(8):
        reconciled = reconcile_findings(
            state=state,
            findings=ten_findings,
            root=tmp_path,
            scanned_files=scanned_service_file,
        )
        state = reconciled.state
        emitted_counts.append(len(reconciled.new_findings))

    after_fix = reconcile_findings(
        state=state,
        findings=ten_findings[:-1],
        root=tmp_path,
        scanned_files=scanned_service_file,
    )
    after_reintroduce = reconcile_findings(
        state=after_fix.state,
        findings=ten_findings,
        root=tmp_path,
        scanned_files=scanned_service_file,
    )

    assert emitted_counts == [10, 0, 0, 0, 0, 0, 0, 0]
    assert after_fix.new_findings == []
    assert len(after_reintroduce.new_findings) == 1


def test_reconcile_preserves_unscanned_files_when_scan_is_partial(
    tmp_path: Path, two_file_findings: tuple[Finding, Finding]
) -> None:
    finding_a, finding_b = two_file_findings

    step_a = reconcile_findings(
        state=SessionState(),
        findings=[finding_a],
        root=tmp_path,
        scanned_files={"a.py"},
    )
    step_b = reconcile_findings(
        state=step_a.state,
        findings=[finding_b],
        root=tmp_path,
        scanned_files={"b.py"},
    )
    clean_b = reconcile_findings(
        state=step_b.state,
        findings=[],
        root=tmp_path,
        scanned_files={"b.py"},
    )

    assert "a.py" in clean_b.state.files
    assert "b.py" not in clean_b.state.files


def test_reconcile_leaves_findings_undelivered_when_truncated(
    *, tmp_path: Path, three_findings: list[Finding], scanned_service_file: set[str]
) -> None:
    none = reconcile_findings(
        state=SessionState(),
        findings=three_findings,
        root=tmp_path,
        scanned_files=scanned_service_file,
        max_delivered=0,
    )
    first = reconcile_findings(
        state=none.state,
        findings=three_findings,
        root=tmp_path,
        scanned_files=scanned_service_file,
        max_delivered=2,
    )
    second = reconcile_findings(
        state=first.state,
        findings=three_findings,
        root=tmp_path,
        scanned_files=scanned_service_file,
    )

    assert none.new_findings == []
    assert none.state == SessionState()
    assert [f.rule for f in first.new_findings] == ["rule-a", "rule-b"]
    assert [f.rule for f in second.new_findings] == ["rule-c"]


def test_reconcile_bounds_state_when_limits_are_exceeded(
    *,
    tmp_path: Path,
    excess_file_findings: list[Finding],
    excess_session_findings: list[Finding],
) -> None:
    per_file = reconcile_findings(
        state=SessionState(),
        findings=excess_file_findings,
        root=tmp_path,
        scanned_files={"big.py"},
    )
    assert len(per_file.state.files["big.py"]) == MAX_FINDINGS_PER_FILE

    per_session = reconcile_findings(
        state=SessionState(),
        findings=excess_session_findings,
        root=tmp_path,
        scanned_files=None,
    )
    assert len(per_session.state.files) == MAX_TRACKED_FILES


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
