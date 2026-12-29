from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.adapters.vcs import GitWorkspaceAdapter
from rulepack.core.errors import DeadlineExceededError, LintError
from rulepack.core.models.lint import ChangedLines
from rulepack.core.ports import WorkspaceVcs
from rulepack.core.shared import apply_deadline
from tests.helpers.integration import run_git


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

    assert GitWorkspaceAdapter.parse_diff_ranges(diff, root=tmp_path) == {
        "a.py": [(2, 4), (13, 14), (21, 21)]
    }


def test_parse_diff_ranges_unquotes_path_when_git_escapes_it(tmp_path: Path) -> None:
    diff = '+++ "b/q\\"x\\303\\261.py"\n@@ -1 +1 @@\n+changed\n'

    assert GitWorkspaceAdapter.parse_diff_ranges(diff, root=tmp_path) == {
        'q"xñ.py': [(1, 1)]
    }


def test_read_changed_lines_skips_git_when_no_files(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    assert (
        workspace_vcs.read_changed_lines(root=tmp_path, files=set()) == ChangedLines()
    )


@pytest.mark.usefixtures("_stub_git_process")
def test_read_changed_lines_caps_each_git_call_when_a_deadline_applies(
    *, tmp_path: Path, git_process: Mock, workspace_vcs: WorkspaceVcs
) -> None:
    clock = iter((100.0, 101.0)).__next__

    with (
        pytest.raises(DeadlineExceededError),
        apply_deadline(100.0625, clock=clock),
    ):
        workspace_vcs.read_changed_lines(root=tmp_path, files={"a.py"})

    assert [call.kwargs["timeout"] for call in git_process.call_args_list] == [
        0.0625,
        0.0,
    ]


def test_read_changed_lines_times_out_when_the_deadline_has_passed(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    with pytest.raises(DeadlineExceededError), apply_deadline(0, clock=lambda: 1):
        workspace_vcs.read_changed_lines(root=fresh_repository, files={"tracked.py"})


def test_read_changed_lines_fails_when_outside_git(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError):
        workspace_vcs.read_changed_lines(root=tmp_path, files={"a.py"})


def test_read_changed_lines_reports_ranges_when_files_are_new_or_modified(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("a = 1\nb = 20\nc = 3\nd = 4\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository,
        files={
            "tracked.py",
            "new.py",
        },
    )

    assert changed == ChangedLines(
        untracked={"new.py"},
        ranges={"tracked.py": [(2, 2), (4, 4)]},
    )


def test_read_changed_lines_keeps_hunks_when_added_lines_resemble_headers(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text(
        "a = 1\n-- old.py\n++ new.py\nb = 2\nc = 3\nd = 40\n", encoding="utf-8"
    )

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(2, 3), (6, 6)]}


def test_read_changed_lines_reports_ranges_when_git_treats_the_file_as_binary(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    (fresh_repository / ".gitattributes").write_text("*.py -diff\n", encoding="utf-8")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(1, 1)]}


def test_read_changed_lines_reports_ranges_when_git_disables_prefixes(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    run_git(fresh_repository, "config", "diff.noprefix", "true")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(1, 1)]}


def test_read_changed_lines_keeps_edits_separate_when_git_joins_hunks(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    run_git(fresh_repository, "config", "diff.interHunkContext", "1")
    tracked_file.write_text("a = 10\nb = 2\nc = 30\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(1, 1), (3, 3)]}


def test_read_changed_lines_reports_ranges_when_path_has_spaces(
    *, fresh_repository: Path, commit: Callable[..., None], workspace_vcs: WorkspaceVcs
) -> None:
    spaced = fresh_repository / "my file.py"
    spaced.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "spaced")
    spaced.write_text("a = 1\nb = 2\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"my file.py"}
    )

    assert changed.ranges == {"my file.py": [(2, 2)]}


def test_read_changed_lines_marks_neighbors_when_lines_are_only_deleted(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("a = 1\nc = 3\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(1, 2)]}


def test_read_changed_lines_counts_file_as_untracked_when_gitignored(
    *, fresh_repository: Path, commit: Callable[..., None], workspace_vcs: WorkspaceVcs
) -> None:
    (fresh_repository / ".gitignore").write_text("scratch/\n", encoding="utf-8")
    commit(fresh_repository, "ignore scratch")
    ignored = fresh_repository / "scratch" / "notes.py"
    ignored.parent.mkdir()
    ignored.write_text("x = 1\n", encoding="utf-8")
    relative = "scratch/notes.py"

    changed = workspace_vcs.read_changed_lines(root=fresh_repository, files={relative})

    assert changed.untracked == {relative}


def test_read_changed_lines_matches_path_literally_when_it_has_glob_characters(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"[st]racked.py"}
    )

    assert changed == ChangedLines()


@pytest.mark.usefixtures("_fail_process_launch")
def test_read_changed_lines_fails_when_git_cannot_start(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError):
        workspace_vcs.read_changed_lines(root=tmp_path, files={"a.py"})


@pytest.mark.usefixtures("_time_out_git")
def test_read_changed_lines_times_out_when_git_does(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(DeadlineExceededError):
        workspace_vcs.read_changed_lines(root=tmp_path, files={"a.py"})


@pytest.mark.usefixtures("_fail_git_command", "_shrink_argv_budget")
def test_read_changed_lines_fails_when_a_git_command_fails(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError):
        workspace_vcs.read_changed_lines(
            root=tmp_path, files={"first_long_name.py", "second_long_name.py"}
        )


@pytest.mark.usefixtures("_spy_on_subprocess", "_shrink_argv_budget")
def test_read_changed_lines_merges_batches_when_paths_exceed_one_command(
    *,
    fresh_repository: Path,
    tracked_file: Path,
    commit: Callable[..., None],
    subprocess_spy: Mock,
    workspace_vcs: WorkspaceVcs,
) -> None:
    second = fresh_repository / "second.py"
    second.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "second")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")
    second.write_text("a = 1\nb = 2\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")
    subprocess_spy.reset_mock()

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py", "second.py", "new.py"}
    )

    assert subprocess_spy.call_count > 2
    assert changed == ChangedLines(
        untracked={"new.py"},
        ranges={"tracked.py": [(1, 1)], "second.py": [(2, 2)]},
    )


@pytest.mark.usefixtures("_stub_git_process_past_its_deadline", "_shrink_argv_budget")
def test_read_changed_lines_times_out_when_the_deadline_passes_between_batches(
    *, tmp_path: Path, git_process_past_its_deadline: Mock, workspace_vcs: WorkspaceVcs
) -> None:
    clock = iter((100.0, 100.25, 101.0)).__next__

    with pytest.raises(DeadlineExceededError), apply_deadline(100.5, clock=clock):
        workspace_vcs.read_changed_lines(
            root=tmp_path, files={"first_long_name.py", "second_long_name.py"}
        )

    assert [
        call.kwargs["timeout"] for call in git_process_past_its_deadline.call_args_list
    ] == [0.5, 0.25, 0.0]


def test_read_changed_lines_counts_committed_lines_when_the_base_is_older(
    *,
    fresh_repository: Path,
    tracked_file: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> None:
    tracked_file.write_text("a = 1\nb = 20\nc = 3\n", encoding="utf-8")
    commit(fresh_repository, "change")

    against_head = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )
    against_parent = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}, base="HEAD~1"
    )

    assert against_head == ChangedLines()
    assert against_parent == ChangedLines(ranges={"tracked.py": [(2, 2)]})
