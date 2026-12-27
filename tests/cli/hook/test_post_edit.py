import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import unshare_local_rule_id
from tests.helpers import run_git

from .helpers import QUIET


def test_post_edit_reports_distinct_ranges_when_matches_share_a_line(
    lint_sandbox: Path,
    run_hook_process: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """Uses a process to prove the hook's real stdin, stderr and exit code."""
    (lint_sandbox / "target.py").write_bytes(
        '"é😀"; print(1); print(2)\r\nprint(\r\n    "é😀"\r\n)\r\n'.encode()
    )

    result = run_hook_process(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        tool_input={"file_path": "target.py"},
    )

    assert (result.returncode, result.stdout) == (2, "")
    lines = result.stderr.splitlines()
    assert [line.partition(" ")[0] for line in lines] == [
        "target.py:1",
        "target.py:1",
        "target.py:2",
    ]


@pytest.mark.usefixtures("_write_violating_target", "_enable_timings")
def test_post_edit_preserves_findings_when_timings_are_enabled(
    violating_target: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit(violating_target.name)

    assert (result.returncode, result.stdout) == (2, "")
    expected_finding = (
        "target.py:3 sample-error: "
        "Sample error check: name the exception instead of a bare `except:`"
    )
    assert [
        line
        for line in result.stderr.splitlines()
        if not line.startswith("rulepack timing ")
    ] == [expected_finding]


@pytest.mark.usefixtures("_write_violating_target", "_enable_timings")
def test_post_edit_reports_all_phases_when_timings_are_enabled(
    violating_target: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit(violating_target.name)

    timings = [
        line.removeprefix("rulepack timing ").split()
        for line in result.stderr.splitlines()
        if line.startswith("rulepack timing ")
    ]
    assert {phase for phase, _ in timings} == {
        "config",
        "packs",
        "merged_config",
        "engine",
    }
    assert all(float(milliseconds) >= 0 for _, milliseconds in timings)


@pytest.mark.usefixtures("_write_violating_target", "_unset_timings")
def test_post_edit_omits_timing_phases_when_timings_are_unset(
    violating_target: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit(violating_target.name)

    assert result.returncode == 2
    assert "rulepack timing " not in result.stderr


def test_post_edit_checks_only_edited_file_when_other_file_has_exception(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    (lint_sandbox / "other.py").write_text(
        "# ast-grep-ignore: sample-error\n" + bare_except_source, encoding="utf-8"
    )
    (lint_sandbox / "target.py").write_text("value = 1\n", encoding="utf-8")

    result = run_post_edit()

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_is_silent_when_repository_has_no_config(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_post_edit(str(violating_target))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_uses_updated_project_config_when_config_changes(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    initial = run_post_edit()
    assert initial.returncode == 2
    assert "sample-error" in initial.stderr

    (lint_sandbox / ".rulepack.toml").write_text(
        'scan.exclude = ["target.py"]\n', encoding="utf-8"
    )
    excluded = run_post_edit()

    assert (excluded.returncode, excluded.stdout, excluded.stderr) == QUIET


def test_post_edit_is_silent_when_file_is_not_scanned(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    unscanned_target: Path,
) -> None:
    result = run_post_edit(str(unscanned_target))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_time_budget_expires(
    *,
    lint_sandbox: Path,
    run_hook_with_short_budget: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook_with_short_budget(
        repository=lint_sandbox, tool_input={"file_path": "target.py"}
    )

    assert result.returncode == 0
    assert "timed out" in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_payload_is_malformed(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox, event="post-edit", tool_input="target.py"
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert "validation error" in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_reports_finding_when_cursor_supplies_workspace_root(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        cwd=None,
        workspace_roots=[str(lint_sandbox)],
        file_path=str(violating_target),
    )

    assert result.returncode == 2
    assert "sample-error" in result.stderr


def test_post_edit_is_silent_when_nested_repo_has_no_config(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    nested = lint_sandbox / "nested"
    nested.mkdir()
    run_git(nested, "init")
    (nested / "target.py").write_text(bare_except_source, encoding="utf-8")

    result = run_post_edit("nested/target.py")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_post_edit_reports_all_findings_when_codex_applies_a_patch(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    for filename in ("first.py", "renamed file.py", "context.py"):
        (lint_sandbox / filename).write_text(bare_except_source, encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_name="apply_patch",
        tool_input={
            "command": (
                "*** Begin Patch\n"
                "*** Add File: first.py\n"
                "+try:\n"
                "+    value = 1\n"
                "+except:\n"
                "+    raise\n"
                "*** Update File: old.py\n"
                "*** Move to: renamed file.py\n"
                "@@\n"
                " *** Add File: context.py\n"
                "-except ValueError:\n"
                "+except:\n"
                "*** End Patch\n"
            )
        },
    )

    assert result.returncode == 2
    assert "first.py:3 sample-error:" in result.stderr
    assert "renamed file.py:3 sample-error:" in result.stderr
    assert "context.py" not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_lint_cannot_run(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    append_sandbox_config('[sources.team]\npath = "missing"\n')
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'packs = ["team/core"]\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    result = run_post_edit()

    assert (result.returncode, result.stdout) == (0, "")
    assert "has no packs.toml" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_write_broken_rule")
def test_post_edit_reports_the_ast_grep_error_when_a_rule_is_broken(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit()

    assert result.returncode == 2
    assert "broken.yml" in result.stderr


def test_post_edit_is_silent_when_the_file_is_outside_the_workspace(
    *,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    tmp_path: Path,
    bare_except_source: str,
) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text(bare_except_source, encoding="utf-8")

    result = run_post_edit(str(outside))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_stage_scan_files")
def test_post_edit_skips_root_file_when_globstar_matches_zero_directories(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit("generated.py")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_stage_scan_files")
def test_post_edit_reports_nested_file_when_single_star_excludes_direct_children(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        tool_input={"file_path": "src/sub/bad.py"},
    )

    assert result.returncode == 2
    assert "bad.py:1 sample-warning:" in result.stderr


@pytest.mark.usefixtures("_write_personal_rule")
def test_post_edit_bounds_output_when_findings_exceed_budget(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    many_violating_files_patch: str,
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_name="apply_patch",
        tool_input={"command": many_violating_files_patch},
    )

    assert result.returncode == 2
    assert len(result.stderr.rstrip("\n")) <= 600
    assert "omitted." in result.stderr
    assert "`rulepack lint --json --personal-rules`" in result.stderr


def test_post_edit_reports_omitted_findings_when_the_next_edit_runs(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    many_violating_files_patch: str,
) -> None:
    def report_files() -> set[str]:
        result = run_hook(
            repository=lint_sandbox,
            event="post-edit",
            session_id="bounded",
            tool_name="apply_patch",
            tool_input={"command": many_violating_files_patch},
        )
        return set(re.findall(r"^(mod_\d+\.py):", result.stderr, flags=re.MULTILINE))

    first = report_files()
    second = report_files()

    assert first
    assert len(first) < 12
    assert second
    assert first.isdisjoint(second)


def test_post_edit_groups_by_project_when_patch_edits_multiple_projects(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    subproject = lint_sandbox / "sub"
    (subproject / "lint" / "rules").mkdir(parents=True)
    (subproject / ".rulepack.toml").write_text("", encoding="utf-8")
    shutil.copy(
        lint_sandbox / "lint" / "rules" / "sample-error.yml",
        subproject / "lint" / "rules",
    )
    (lint_sandbox / "app.py").write_text(bare_except_source, encoding="utf-8")
    (subproject / "app.py").write_text(bare_except_source, encoding="utf-8")
    patch = (
        "*** Begin Patch\n"
        "*** Add File: app.py\n+pass\n"
        "*** Add File: sub/app.py\n+pass\n"
        "*** End Patch\n"
    )

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_name="apply_patch",
        tool_input={"command": patch},
    )

    assert result.returncode == 2
    assert [
        line.partition(" sample-error:")[0] for line in result.stderr.splitlines()
    ] == ["app.py:3", "sub/app.py:3"]


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_reports_findings_when_second_project_is_clean(
    run_two_project_patch: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_two_project_patch()

    assert result.returncode == 2
    assert result.stderr.count("target.py:1 sample-warning:") == 2
    assert "rulepack hook:" not in result.stderr


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_reports_completed_project_once_when_second_project_fails(
    run_two_project_patch: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    first = run_two_project_patch(failing=True)
    assert first.returncode == 2
    assert first.stderr.count("target.py:1 sample-warning:") == 2
    assert "scan incomplete" in first.stderr

    repeated = run_two_project_patch(failing=True)
    assert repeated.returncode == 0
    assert "sample-warning" not in repeated.stderr
    assert "scan incomplete" in repeated.stderr


@pytest.mark.usefixtures("_invert_source_examples", "_feed_post_edit_payload")
def test_consumer_hook_passes_when_dependency_rule_tests_fail(
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (path_consumer / "target.py").write_text("x = 1\n", encoding="utf-8")

    completed = run_rulepack("hook", "post-edit", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""


@pytest.mark.usefixtures("_write_uncommitted_file", "_cause_ast_grep_error")
def test_hook_reports_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_event: str,
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    result = run_hook(
        repository=shared_id_repository,
        event=hook_event,
        tool_input={"file_path": "edited.py"},
    )

    assert (result.returncode, result.stdout) == (2, "")
    assert ast_grep_error in result.stderr


@pytest.mark.usefixtures("_write_uncommitted_file", "_cause_ast_grep_error")
def test_hook_matches_unshared_id_when_a_local_rule_shares_its_id(
    *,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_event: str,
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    shared = run_hook(
        repository=shared_id_repository,
        event=hook_event,
        tool_input={"file_path": "edited.py"},
    )
    assert (shared.returncode, shared.stdout) == (2, "")
    assert ast_grep_error in shared.stderr

    unshare_local_rule_id(shared_id_repository)
    unshared = run_hook(
        repository=shared_id_repository,
        event=hook_event,
        tool_input={"file_path": "edited.py"},
    )

    assert (unshared.returncode, unshared.stdout, unshared.stderr) == (
        shared.returncode,
        shared.stdout,
        shared.stderr,
    )
