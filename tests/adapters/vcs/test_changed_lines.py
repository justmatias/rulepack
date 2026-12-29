from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from rulepack.adapters.vcs import GitWorkspaceAdapter
from rulepack.core.errors import DeadlineExceededError, LintError
from rulepack.core.models.lint import ChangedLines, ChangedSelection
from rulepack.core.ports import WorkspaceVcs
from rulepack.core.shared import apply_deadline
from tests.helpers.integration import run_git
from tests.helpers.pure import list_relative_names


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


@pytest.mark.usefixtures("_hide_git")
def test_read_changed_lines_fails_when_git_cannot_start(
    tmp_path: Path, workspace_vcs: WorkspaceVcs
) -> None:
    with pytest.raises(LintError):
        workspace_vcs.read_changed_lines(root=tmp_path, files={"a.py"})


def test_read_changed_lines_times_out_when_git_outlives_the_deadline(
    *,
    fresh_repository: Path,
    workspace_vcs: WorkspaceVcs,
    frozen_clock: Callable[[], float],
) -> None:
    # Time is left, so git starts, and no git process finishes in a microsecond.
    with (
        apply_deadline(100.000001, clock=frozen_clock),
        pytest.raises(DeadlineExceededError),
    ):
        workspace_vcs.read_changed_lines(root=fresh_repository, files={"a.py"})


@pytest.mark.usefixtures("_delete_committed_blob")
def test_read_changed_lines_fails_when_git_cannot_read_the_committed_content(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("a = 10\n", encoding="utf-8")

    with pytest.raises(LintError, match=r"git .* diff -U0 .* failed: "):
        workspace_vcs.read_changed_lines(root=fresh_repository, files={"tracked.py"})


@pytest.mark.usefixtures("_shrink_argv_budget", "_trace_git")
def test_read_changed_lines_merges_batches_when_paths_exceed_one_command(
    *,
    fresh_repository: Path,
    tracked_file: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
    git_trace: Path,
) -> None:
    second = fresh_repository / "second.py"
    second.write_text("a = 1\n", encoding="utf-8")
    commit(fresh_repository, "second")
    tracked_file.write_text("a = 10\nb = 2\nc = 3\n", encoding="utf-8")
    second.write_text("a = 1\nb = 2\n", encoding="utf-8")
    (fresh_repository / "new.py").write_text("x = 1\n", encoding="utf-8")
    git_trace.write_text("", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py", "second.py", "new.py"}
    )

    assert git_trace.read_text(encoding="utf-8").count("diff -U0") > 1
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


def test_read_changed_lines_reports_the_whole_file_when_it_was_renamed(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    before = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={tracked_file.name}
    )
    run_git(fresh_repository, "mv", tracked_file.name, "moved.py")

    changed = workspace_vcs.list_changed_files(root=fresh_repository)
    lines = workspace_vcs.read_changed_lines(root=fresh_repository, files={"moved.py"})

    assert before == ChangedLines()
    assert isinstance(changed, ChangedSelection)
    assert changed.files == [fresh_repository / "moved.py"]
    assert lines.ranges == {"moved.py": [(1, 3)]}


def test_read_changed_lines_reports_only_new_lines_when_others_shift_down(
    *, fresh_repository: Path, tracked_file: Path, workspace_vcs: WorkspaceVcs
) -> None:
    tracked_file.write_text("x = 0\ny = 0\na = 1\nb = 2\nc = 3\n", encoding="utf-8")

    changed = workspace_vcs.read_changed_lines(
        root=fresh_repository, files={"tracked.py"}
    )

    assert changed.ranges == {"tracked.py": [(1, 2)]}


def test_changed_files_and_lines_cover_every_file_when_names_exceed_one_command(
    *,
    fresh_repository: Path,
    many_long_names: list[str],
    workspace_vcs: WorkspaceVcs,
) -> None:
    changed = workspace_vcs.list_changed_files(root=fresh_repository)
    lines = workspace_vcs.read_changed_lines(
        root=fresh_repository, files=set(many_long_names)
    )

    assert isinstance(changed, ChangedSelection)
    assert list_relative_names(changed.files, fresh_repository) == many_long_names
    assert lines.untracked == set(many_long_names)
