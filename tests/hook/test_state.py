from pathlib import Path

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

from .conftest import FindingFactory


def test_reconcile_emits_only_new_findings_when_findings_change_across_edits(
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    finding_a = finding_factory.build(line=1, rule="rule-a", message="A")
    finding_b = finding_factory.build(line=2, rule="rule-b", message="B")
    finding_c = finding_factory.build(line=3, rule="rule-c", message="C")
    scanned = {"src/service.py"}

    step_1 = reconcile_findings(
        state=SessionState(),
        findings=[finding_a, finding_b],
        root=tmp_path,
        scanned_files=scanned,
    )
    step_2 = reconcile_findings(
        state=step_1.state,
        findings=[finding_a, finding_b, finding_c],
        root=tmp_path,
        scanned_files=scanned,
    )
    step_3 = reconcile_findings(
        state=step_2.state,
        findings=[finding_a, finding_c],
        root=tmp_path,
        scanned_files=scanned,
    )
    step_4 = reconcile_findings(
        state=step_3.state,
        findings=[finding_a, finding_b, finding_c],
        root=tmp_path,
        scanned_files=scanned,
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
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    base = finding_factory.build(line=1)
    first = reconcile_findings(
        state=SessionState(),
        findings=[base],
        root=tmp_path,
        scanned_files={"src/service.py"},
    )
    shifted = reconcile_findings(
        state=first.state,
        findings=[base.model_copy(update={"line": 15})],
        root=tmp_path,
        scanned_files={"src/service.py"},
    )

    assert len(first.new_findings) == 1
    assert shifted.new_findings == []


def test_reconcile_tracks_occurrences_when_findings_are_identical(
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    occ_1 = finding_factory.build(line=1)
    occ_2 = occ_1.model_copy(update={"line": 2})
    occ_3 = occ_1.model_copy(update={"line": 3})
    scanned = {"src/service.py"}

    initial = reconcile_findings(
        state=SessionState(),
        findings=[occ_1, occ_2],
        root=tmp_path,
        scanned_files=scanned,
    )
    fixed_one = reconcile_findings(
        state=initial.state,
        findings=[occ_2],
        root=tmp_path,
        scanned_files=scanned,
    )
    reintroduced = reconcile_findings(
        state=fixed_one.state,
        findings=[occ_2, occ_3],
        root=tmp_path,
        scanned_files=scanned,
    )

    assert len(initial.new_findings) == 2
    assert fixed_one.new_findings == []
    assert reintroduced.new_findings == [occ_3]


def test_reconcile_preserves_unscanned_files_when_scan_is_partial(
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    finding_a = finding_factory.build(file="a.py", rule="rule-a", message="A")
    finding_b = finding_factory.build(file="b.py", rule="rule-b", message="B")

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
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    findings = [
        finding_factory.build(line=1, rule="rule-a", message="A"),
        finding_factory.build(line=2, rule="rule-b", message="B"),
        finding_factory.build(line=3, rule="rule-c", message="C"),
    ]
    scanned = {"src/service.py"}

    none = reconcile_findings(
        state=SessionState(),
        findings=findings,
        root=tmp_path,
        scanned_files=scanned,
        max_delivered=0,
    )
    first = reconcile_findings(
        state=none.state,
        findings=findings,
        root=tmp_path,
        scanned_files=scanned,
        max_delivered=2,
    )
    second = reconcile_findings(
        state=first.state,
        findings=findings,
        root=tmp_path,
        scanned_files=scanned,
    )

    assert none.new_findings == []
    assert none.state == SessionState()
    assert [f.rule for f in first.new_findings] == ["rule-a", "rule-b"]
    assert [f.rule for f in second.new_findings] == ["rule-c"]


def test_reconcile_bounds_state_when_limits_are_exceeded(
    tmp_path: Path, finding_factory: type[FindingFactory]
) -> None:
    many_findings = [
        finding_factory.build(file="big.py", line=index, rule=f"r-{index:04d}")
        for index in range(MAX_FINDINGS_PER_FILE + 10)
    ]
    per_file = reconcile_findings(
        state=SessionState(),
        findings=many_findings,
        root=tmp_path,
        scanned_files={"big.py"},
    )
    assert len(per_file.state.files["big.py"]) == MAX_FINDINGS_PER_FILE

    many_files = [
        finding_factory.build(file=f"f-{index:04d}.py", line=1)
        for index in range(MAX_TRACKED_FILES + 5)
    ]
    per_session = reconcile_findings(
        state=SessionState(),
        findings=many_files,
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


def test_session_state_persists_and_prunes_when_saved(
    tmp_path: Path, stale_state_files: list[Path]
) -> None:
    state_path = tmp_path / f"{STATE_FILE_PREFIX}one.json"
    assert load_session_state(state_path) == SessionState()

    state_path.write_text("{not-valid-json", encoding="utf-8")
    assert load_session_state(state_path) == SessionState()

    state = SessionState(files={"a.py": {'["r","m"]': 1}})
    save_session_state(path=state_path, state=state)
    assert state_path.is_file()
    assert load_session_state(state_path) == state

    save_session_state(path=state_path, state=SessionState())
    assert not state_path.exists()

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
