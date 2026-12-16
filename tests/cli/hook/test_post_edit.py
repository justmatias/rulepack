import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests import run_git

from .helpers import QUIET, read_gemini_context


def test_post_edit_reports_distinct_ranges_when_matches_share_a_line(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / "target.py").write_bytes(
        '"é😀"; print(1); print(2)\r\nprint(\r\n    "é😀"\r\n)\r\n'.encode()
    )

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        min_severity="warning",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    lines = result.stderr.splitlines()
    assert lines[0] == (
        "target.py sample-warning: Sample warning check: log instead of calling print(). "
        "Lines 1:7-1:15, 1:17-1:25, 2:1-4:2."
    )


@pytest.mark.usefixtures("_enable_timings")
def test_post_edit_preserves_findings_when_timings_are_enabled(
    violating_target: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit(violating_target.name)

    assert (result.returncode, result.stdout) == (2, "")
    expected_finding = (
        "target.py sample-error: "
        "Sample error check: name the exception instead of a bare `except:`. "
        "Lines 3:1-4:10."
    )
    assert [
        line
        for line in result.stderr.splitlines()
        if not line.startswith("rulepack timing ")
    ] == [expected_finding]


@pytest.mark.usefixtures("_enable_timings")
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


@pytest.mark.usefixtures("_unset_timings")
def test_post_edit_omits_timing_phases_when_timings_are_unset(
    violating_target: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_post_edit(violating_target.name)

    assert result.returncode == 2
    assert "rulepack timing " not in result.stderr


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_shows_one_capped_note_when_notes_are_requested(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        min_severity="warning",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert [line for line in result.stderr.splitlines() if " note: " in line] == [
        "sample-warning note: Use logging " + "x" * 228
    ]


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_omits_notes_when_notes_are_not_requested(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="warning",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "note:" not in result.stderr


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


def test_post_edit_is_silent_when_repository_has_no_config(
    *,
    lint_sandbox: Path,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_post_edit(str(violating_target))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_post_edit_is_silent_when_file_is_not_scanned(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    unscanned_target: Path,
) -> None:
    result = run_post_edit(str(unscanned_target))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_personal_rule")
def test_post_edit_is_silent_when_hooks_are_disabled(
    *,
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
    append_sandbox_config: Callable[[str], None],
) -> None:
    append_sandbox_config("[hooks]\nenabled = false\n")

    result = run_post_edit(str(violating_target))

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_post_edit_warns_when_time_budget_expires(
    run_post_edit: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    append_sandbox_config("[hooks]\ntimeout = 0.000001\n")

    result = run_post_edit()

    assert result.returncode == 0
    assert "timed out" in result.stderr


@pytest.mark.usefixtures("violating_target")
def test_post_edit_warns_when_payload_is_malformed(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox, event="post-edit", tool_input="target.py"
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert "validation error" in result.stderr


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


@pytest.mark.usefixtures("violating_target")
def test_post_edit_uses_installed_cli_when_repo_has_matching_module(
    lint_sandbox: Path, run_post_edit: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / "rulepack.py").write_text("value = 1\n", encoding="utf-8")

    result = run_post_edit()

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
    assert "first.py sample-error:" in result.stderr
    assert "renamed file.py sample-error:" in result.stderr
    assert "context.py" not in result.stderr


@pytest.mark.usefixtures("violating_target")
def test_post_edit_is_silent_when_codex_patch_only_deletes_files(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_name="apply_patch",
        tool_input={
            "command": "*** Begin Patch\n*** Delete File: target.py\n*** End Patch\n"
        },
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_post_edit_reports_finding_when_codex_patch_header_has_padding(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    padded_add_header: str,
    bare_except_source: str,
) -> None:
    added_lines = "".join(f"+{line}\n" for line in bare_except_source.splitlines())
    patch = f"*** Begin Patch\n{padded_add_header}\n{added_lines}*** End Patch\n"

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_name="apply_patch",
        tool_input={"command": patch},
    )

    assert result.returncode == 2
    assert "target.py sample-error:" in result.stderr
    assert "Lines 3:1-4:10." in result.stderr


@pytest.mark.usefixtures("violating_target")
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


@pytest.mark.usefixtures("violating_target", "_write_broken_rule")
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
    result = run_post_edit("generated.py", notes=True)

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_stage_scan_files")
def test_post_edit_reports_nested_file_when_single_star_excludes_direct_children(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        min_severity="warning",
        tool_input={"file_path": "src/sub/bad.py"},
    )

    assert result.returncode == 2
    assert "bad.py sample-warning:" in result.stderr
    assert "Line 1." in result.stderr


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
    assert "`rulepack lint --json-details --personal-rules`" in result.stderr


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
        return set(re.findall(r"^(mod_\d+\.py) ", result.stderr, flags=re.MULTILINE))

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
    ] == ["app.py", "sub/app.py"]


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_reports_findings_when_second_project_is_clean(
    run_two_project_patch: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_two_project_patch()

    assert result.returncode == 2
    assert "target.py sample-warning:" in result.stderr
    assert "Lines 1:1-1:9, 1:11-1:19." in result.stderr
    assert "rulepack hook:" not in result.stderr


@pytest.mark.usefixtures(
    "_append_long_note_to_sample_warning", "_write_repeated_warning_target"
)
def test_post_edit_reports_completed_project_once_when_second_project_fails(
    *,
    run_two_project_patch: Callable[..., subprocess.CompletedProcess[str]],
    failing_project_settings: str,
) -> None:
    first = run_two_project_patch(failing_project_settings)
    assert first.returncode == 2
    assert first.stderr.count("target.py sample-warning:") == 1
    assert "Lines 1:1-1:9, 1:11-1:19." in first.stderr
    assert first.stderr.count("sample-warning note:") == 1
    assert "scan incomplete" in first.stderr

    repeated = run_two_project_patch(failing_project_settings)
    assert repeated.returncode == 0
    assert "sample-warning" not in repeated.stderr
    assert "scan incomplete" in repeated.stderr


@pytest.mark.usefixtures("_write_personal_rule")
def test_gemini_bounds_only_added_context_when_tool_result_is_large(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    many_violating_files_patch: str,
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="AfterTool",
        tool_name="apply_patch",
        tool_input={"command": many_violating_files_patch},
        tool_response={"llmContent": 'quoted "result"\n' * 1000},
    )
    context = read_gemini_context(result)
    assert len(context) <= 600
    assert "mod_00.py" in context
    assert "omitted." in context
