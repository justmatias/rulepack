from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import Finding
from rulepack.hook import (
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    ProjectScan,
    SessionState,
)
from rulepack.hook.attribution import (
    ChangedLines,
    collect_changed_lines,
    parse_diff_ranges,
)
from rulepack.lint import StepResult
from tests.conftest import FindingFactory


def test_parse_diff_ranges_keeps_added_lines_when_hunks_add_delete_and_malformed(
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

    assert parse_diff_ranges(diff, root=tmp_path) == {"a.py": [(2, 4), (21, 21)]}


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
    assert collect_changed_lines(root=tmp_path, files=set(), timeout=5.0) == (
        ChangedLines(available=True)
    )


def test_collect_changed_lines_is_unavailable_when_outside_git(tmp_path: Path) -> None:
    changed = collect_changed_lines(root=tmp_path, files={"a.py"}, timeout=5.0)

    assert not changed.available


def test_collect_changed_lines_reports_ranges_when_files_are_new_or_modified(
    git_repository: Path, commit: Callable[..., None]
) -> None:
    tracked = git_repository / "tracked.py"
    tracked.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    commit(git_repository, "tracked")
    tracked.write_text("a = 1\nb = 20\nc = 3\nd = 4\n", encoding="utf-8")
    (git_repository / "new.py").write_text("x = 1\n", encoding="utf-8")

    changed = collect_changed_lines(
        root=git_repository, files={"tracked.py", "new.py"}, timeout=5.0
    )

    assert changed == ChangedLines(
        available=True,
        untracked={"new.py"},
        ranges={"tracked.py": [(2, 2), (4, 4)]},
    )


def test_collect_changed_lines_reports_ranges_when_path_has_spaces(
    git_repository: Path, commit: Callable[..., None]
) -> None:
    spaced = git_repository / "my file.py"
    spaced.write_text("a = 1\n", encoding="utf-8")
    commit(git_repository, "spaced")
    spaced.write_text("a = 1\nb = 2\n", encoding="utf-8")

    changed = collect_changed_lines(
        root=git_repository, files={"my file.py"}, timeout=5.0
    )

    assert changed.ranges == {"my file.py": [(2, 2)]}


@pytest.mark.usefixtures("_fail_git_start")
def test_collect_changed_lines_is_unavailable_when_git_cannot_start(
    tmp_path: Path,
) -> None:
    changed = collect_changed_lines(root=tmp_path, files={"a.py"}, timeout=5.0)

    assert not changed.available


@pytest.mark.usefixtures("_fail_git_command")
def test_collect_changed_lines_is_unavailable_when_git_command_fails(
    tmp_path: Path,
) -> None:
    changed = collect_changed_lines(root=tmp_path, files={"a.py"}, timeout=5.0)

    assert not changed.available


def test_formatter_lists_observed_files_first_when_fallback_findings_are_more_severe(
    finding_factory: type[FindingFactory],
) -> None:
    fallback_finding = finding_factory.build(
        file="dirty.py", line=1, severity="error", rule="r-dirty", message="Dirty."
    )
    observed_finding = finding_factory.build(
        file="edited.py", line=2, severity="warning", rule="r-edit", message="Edited."
    )
    report = FindingsFormatter(
        include_notes=False,
        char_budget=STOP_CHAR_BUDGET,
        retrieval_command="rulepack lint --json-details --changed",
    ).format([
        ProjectScan(
            scan=StepResult(ok=False, findings=[fallback_finding, observed_finding]),
            priority_files={"edited.py"},
        )
    ])

    assert len(report.lines) == 2
    assert report.lines[0].startswith("edited.py ")
    assert report.lines[1].startswith("dirty.py ")


def test_session_state_keeps_observed_files_when_saved_without_findings(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state.json"
    state = SessionState().with_edited_files(set()).with_edited_files({"edited.py"})
    result = state.reconcile(findings=[], root=tmp_path, scanned_files={"edited.py"})
    assert not path.exists()

    result.state.save(path)

    assert SessionState.load(path).edited_files == ["edited.py"]
