from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.engine import Finding
from rulepack.hook.attribution import (
    ChangedLines,
    collect_changed_lines,
    parse_diff_ranges,
)
from rulepack.utils import apply_deadline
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

    assert parse_diff_ranges(diff, root=tmp_path) == {
        "a.py": [(2, 4), (13, 14), (21, 21)]
    }


def test_parse_diff_ranges_unquotes_path_when_git_escapes_it(tmp_path: Path) -> None:
    diff = '+++ "b/q\\"x\\303\\261.py"\n@@ -1 +1 @@\n+changed\n'

    assert parse_diff_ranges(diff, root=tmp_path) == {'q"xñ.py': [(1, 1)]}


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
    assert collect_changed_lines(set(), root=tmp_path) == (ChangedLines(available=True))


@pytest.mark.usefixtures("_stub_git_process")
def test_collect_changed_lines_caps_each_git_call_when_a_deadline_applies(
    *, tmp_path: Path, git_process: Mock, ticking_clock: Callable[[], float]
) -> None:
    with apply_deadline(100.0625, clock=ticking_clock):
        changed = collect_changed_lines({"a.py"}, root=tmp_path)

    assert not changed.available
    assert [call.kwargs["timeout"] for call in git_process.call_args_list] == [
        0.0625,
        0.0,
    ]


def test_collect_changed_lines_is_unavailable_when_the_deadline_has_passed(
    *, fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    with apply_deadline(0, clock=lambda: 1):
        changed = collect_changed_lines({"tracked.py"}, root=fresh_repository)

    assert not changed.available


def test_collect_changed_lines_is_unavailable_when_outside_git(tmp_path: Path) -> None:
    changed = collect_changed_lines({"a.py"}, root=tmp_path)

    assert not changed.available


def test_collect_changed_lines_reports_ranges_when_files_are_new_or_modified(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 1\nb = 20\nc = 3\nd = 4\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")

    changed = collect_changed_lines(
        {
            "tracked.py",
            "new.py",
        },
        root=fresh_repository,
    )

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

    changed = collect_changed_lines({"tracked.py"}, root=fresh_repository)

    assert changed.ranges == {"tracked.py": [(2, 3), (6, 6)]}


def test_collect_changed_lines_reports_ranges_when_git_disables_prefixes(
    fresh_repository: Path, tracked_file: Path
) -> None:
    run_git(fresh_repository, "config", "diff.noprefix", "true")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = collect_changed_lines({"tracked.py"}, root=fresh_repository)

    assert changed.ranges == {"tracked.py": [(1, 1)]}


def test_collect_changed_lines_keeps_edits_separate_when_git_joins_hunks(
    fresh_repository: Path, tracked_file: Path
) -> None:
    run_git(fresh_repository, "config", "diff.interHunkContext", "1")
    tracked_file.write_text("a = 10\nb = 2\nc = 30\n", encoding="utf-8")

    changed = collect_changed_lines({"tracked.py"}, root=fresh_repository)

    assert changed.ranges == {"tracked.py": [(1, 1), (3, 3)]}


def test_collect_changed_lines_reports_ranges_when_path_has_spaces(
    fresh_repository: Path, commit: Callable[..., None]
) -> None:
    spaced = fresh_repository / "my file.py"
    spaced.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "spaced")
    spaced.write_text("a = 1\nb = 2\n", encoding="utf-8")

    changed = collect_changed_lines({"my file.py"}, root=fresh_repository)

    assert changed.ranges == {"my file.py": [(2, 2)]}


def test_collect_changed_lines_marks_neighbors_when_lines_are_only_deleted(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 1\nc = 3\n", encoding="utf-8")

    changed = collect_changed_lines({"tracked.py"}, root=fresh_repository)

    assert changed.ranges == {"tracked.py": [(1, 2)]}


def test_collect_changed_lines_counts_file_as_untracked_when_gitignored(
    fresh_repository: Path, ignored_file: Path
) -> None:
    relative = ignored_file.relative_to(fresh_repository).as_posix()

    changed = collect_changed_lines({relative}, root=fresh_repository)

    assert changed.untracked == {relative}


def test_collect_changed_lines_matches_path_literally_when_it_has_glob_characters(
    fresh_repository: Path, tracked_file: Path
) -> None:
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = collect_changed_lines({"[st]racked.py"}, root=fresh_repository)

    assert changed == ChangedLines(available=True)


@pytest.mark.usefixtures("_fail_process_launch")
def test_collect_changed_lines_is_unavailable_when_git_cannot_start(
    tmp_path: Path,
) -> None:
    changed = collect_changed_lines({"a.py"}, root=tmp_path)

    assert not changed.available


@pytest.mark.usefixtures("_time_out_git")
def test_collect_changed_lines_is_unavailable_when_git_times_out(
    tmp_path: Path,
) -> None:
    changed = collect_changed_lines({"a.py"}, root=tmp_path)

    assert not changed.available


@pytest.mark.usefixtures("_fail_git_command", "_shrink_argv_budget")
def test_collect_changed_lines_is_unavailable_when_git_command_fails(
    tmp_path: Path,
) -> None:
    changed = collect_changed_lines(
        {"first_long_name.py", "second_long_name.py"}, root=tmp_path
    )

    assert not changed.available


@pytest.mark.usefixtures("_spy_on_subprocess", "_shrink_argv_budget")
def test_collect_changed_lines_merges_batches_when_paths_exceed_one_command(
    *,
    fresh_repository: Path,
    tracked_file: Path,
    commit: Callable[..., None],
    subprocess_spy: Mock,
) -> None:
    second = fresh_repository / "second.py"
    second.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "second")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")
    second.write_text("a = 1\nb = 2\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")
    subprocess_spy.reset_mock()

    changed = collect_changed_lines(
        {"tracked.py", "second.py", "new.py"}, root=fresh_repository
    )

    assert subprocess_spy.call_count > 2
    assert changed == ChangedLines(
        available=True,
        untracked={"new.py"},
        ranges={"tracked.py": [(1, 1)], "second.py": [(2, 2)]},
    )


@pytest.mark.usefixtures("_stub_git_process_past_its_deadline", "_shrink_argv_budget")
def test_collect_changed_lines_is_unavailable_when_the_deadline_passes_between_batches(
    *, tmp_path: Path, git_process_past_its_deadline: Mock
) -> None:
    clock = iter((100.0, 100.25, 101.0)).__next__

    with apply_deadline(100.5, clock=clock):
        changed = collect_changed_lines(
            {"first_long_name.py", "second_long_name.py"}, root=tmp_path
        )

    assert not changed.available
    assert [
        call.kwargs["timeout"] for call in git_process_past_its_deadline.call_args_list
    ] == [0.5, 0.25, 0.0]
