import math
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.engine import Finding
from rulepack.hook import (
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    ProjectScan,
    SessionState,
)
from rulepack.hook.attribution import ChangedLines, GitChangeCollector
from rulepack.lint import StepResult
from tests.conftest import FindingFactory
from tests.helpers import run_git


def test_parse_diff_ranges_marks_changed_lines_when_hunks_add_delete_and_malformed(
    tmp_path: Path,
) -> None:
    diff = (
        "diff --git a/a.py b/a.py\n"
        "--- a/a.py\n"
        "+++ b/a.py\n"
        "@@ -1,0 +2,3 @@\n"
        "+line2\n"
        "+line3\n"
        "+line4\n"
        "@@ -10,2 +13,0 @@\n"
        "-deleted\n"
        "@@ -20 +21 @@\n"
        "+single\n"
        "diff --git a/deleted.py b/deleted.py\n"
        "--- a/deleted.py\n"
        "+++ /dev/null\n"
        "@@ -1 +0,0 @@\n"
        "-gone\n"
        "diff --git a/odd.py b/odd.py\n"
        "+++ b/odd.py\n"
        "@@ malformed header\n"
    )

    collector = GitChangeCollector(root=tmp_path, deadline=math.inf)
    assert collector.parse_diff_ranges(diff) == {"a.py": [(2, 4), (13, 14), (21, 21)]}


def test_parse_diff_ranges_unquotes_path_when_git_escapes_it(tmp_path: Path) -> None:
    diff = '+++ "b/q\\"x\\303\\261.py"\n@@ -1 +1 @@\n+changed\n'

    collector = GitChangeCollector(root=tmp_path, deadline=math.inf)
    assert collector.parse_diff_ranges(diff) == {'q"xñ.py': [(1, 1)]}


def test_finding_is_attributable_when_untracked_or_overlapping_changes(
    *, changed_lines: ChangedLines, attributable_finding: Finding, tmp_path: Path
) -> None:
    assert changed_lines.is_attributable(attributable_finding, root=tmp_path)


def test_finding_is_not_attributable_when_outside_changes(
    *, changed_lines: ChangedLines, unattributable_finding: Finding, tmp_path: Path
) -> None:
    assert not changed_lines.is_attributable(unattributable_finding, root=tmp_path)


def test_every_finding_is_attributable_when_changes_are_unavailable(
    finding_factory: type[FindingFactory], tmp_path: Path
) -> None:
    finding = finding_factory.build(file="other.py", line=1)

    assert ChangedLines(available=False).is_attributable(finding, root=tmp_path)


def test_collect_changed_lines_skips_git_when_no_files(tmp_path: Path) -> None:
    assert GitChangeCollector(root=tmp_path, deadline=math.inf).collect_changed_lines(
        set()
    ) == (ChangedLines(available=True))


@pytest.mark.usefixtures("_expire_attribution_deadline")
def test_collect_changed_lines_stops_when_git_uses_the_remaining_budget(
    tmp_path: Path, git_process: Mock
) -> None:
    collector = GitChangeCollector(root=tmp_path, deadline=100.0625)

    changed = collector.collect_changed_lines({"a.py"})

    assert not changed.available
    assert git_process.call_count == 1
    assert git_process.call_args.kwargs["timeout"] == 0.0625


def test_collect_changed_lines_is_unavailable_when_outside_git(tmp_path: Path) -> None:
    changed = GitChangeCollector(
        root=tmp_path, deadline=math.inf
    ).collect_changed_lines({"a.py"})

    assert not changed.available


def test_collect_changed_lines_reports_ranges_when_files_are_new_or_modified(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 1\nb = 20\nc = 3\nd = 4\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"tracked.py", "new.py"})

    assert changed == ChangedLines(
        available=True,
        untracked={"new.py"},
        ranges={"tracked.py": [(2, 2), (4, 4)]},
    )


def test_collect_changed_lines_keeps_hunks_when_added_lines_resemble_headers(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text(
        "a = 1\n-- old.py\n++ new.py\nb = 2\nc = 3\nd = 40\n", encoding="utf-8"
    )

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"tracked.py"})

    assert changed.ranges == {"tracked.py": [(2, 3), (6, 6)]}


def test_collect_changed_lines_reports_ranges_when_git_disables_prefixes(
    fresh_repository: Path, tracked_file: Path
) -> None:
    run_git(fresh_repository, "config", "diff.noprefix", "true")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"tracked.py"})

    assert changed.ranges == {"tracked.py": [(1, 1)]}


def test_collect_changed_lines_keeps_edits_separate_when_git_joins_hunks(
    fresh_repository: Path, tracked_file: Path
) -> None:
    run_git(fresh_repository, "config", "diff.interHunkContext", "1")
    tracked_file.write_text("a = 10\nb = 2\nc = 30\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"tracked.py"})

    assert changed.ranges == {"tracked.py": [(1, 1), (3, 3)]}


def test_collect_changed_lines_reports_ranges_when_path_has_spaces(
    fresh_repository: Path, commit: Callable[..., None]
) -> None:
    spaced = fresh_repository / "my file.py"
    spaced.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "spaced")
    spaced.write_text("a = 1\nb = 2\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"my file.py"})

    assert changed.ranges == {"my file.py": [(2, 2)]}


def test_collect_changed_lines_marks_neighbors_when_lines_are_only_deleted(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 1\nc = 3\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"tracked.py"})

    assert changed.ranges == {"tracked.py": [(1, 2)]}


def test_collect_changed_lines_counts_file_as_untracked_when_gitignored(
    fresh_repository: Path, ignored_file: Path
) -> None:
    relative = ignored_file.relative_to(fresh_repository).as_posix()

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({relative})

    assert changed.untracked == {relative}


def test_collect_changed_lines_matches_path_literally_when_it_has_glob_characters(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = GitChangeCollector(
        root=fresh_repository, deadline=math.inf
    ).collect_changed_lines({"[st]racked.py"})

    assert changed == ChangedLines(available=True)


@pytest.mark.usefixtures("_fail_git_launch")
def test_collect_changed_lines_is_unavailable_when_git_cannot_start(
    tmp_path: Path,
) -> None:
    changed = GitChangeCollector(
        root=tmp_path, deadline=math.inf
    ).collect_changed_lines({"a.py"})

    assert not changed.available


@pytest.mark.usefixtures("_time_out_git")
def test_collect_changed_lines_is_unavailable_when_git_times_out(
    tmp_path: Path,
) -> None:
    changed = GitChangeCollector(
        root=tmp_path, deadline=math.inf
    ).collect_changed_lines({"a.py"})

    assert not changed.available


@pytest.mark.usefixtures("_fail_git_command")
def test_collect_changed_lines_is_unavailable_when_git_command_fails(
    tmp_path: Path,
) -> None:
    changed = GitChangeCollector(
        root=tmp_path, deadline=math.inf
    ).collect_changed_lines({"a.py"})

    assert not changed.available


def test_formatter_lists_observed_files_first_when_fallback_findings_are_more_severe(
    finding_factory: type[FindingFactory], observed_path: str
) -> None:
    fallback_finding = finding_factory.build(
        file="dirty.py", line=1, severity="error", rule="r-dirty", message="Dirty."
    )
    observed_finding = finding_factory.build(
        file=observed_path, line=2, severity="warning", rule="r-edit", message="Edited."
    )
    report = FindingsFormatter(
        include_notes=False,
        char_budget=STOP_CHAR_BUDGET,
        retrieval_command="rulepack lint --json --changed",
    ).format([
        ProjectScan(
            scan=StepResult(ok=False, findings=[fallback_finding, observed_finding]),
            priority_files={"src/edited.py"},
        )
    ])

    assert len(report.lines) == 2
    assert report.lines[0].startswith(f"{observed_path} ")
    assert report.lines[1].startswith("dirty.py ")


def test_session_state_keeps_observed_files_when_saved_without_findings(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state.json"
    state = SessionState().with_edited_files({"edited.py"})
    result = state.reconcile(findings=[], root=tmp_path, scanned_files={"edited.py"})
    assert not path.exists()

    result.finalize([]).save(path)

    assert SessionState.load(path).edited_files == ["edited.py"]
