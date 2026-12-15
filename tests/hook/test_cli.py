import math
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.hook import lint_within_budget
from tests import run_git

# The hook keeps its stop marker in the temp directory, so every test isolates it.
pytestmark = pytest.mark.usefixtures("_isolate_temp_directory")

QUIET = (0, "", "")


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
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert {
        line.split(": sample-warning")[0] for line in result.stderr.splitlines()
    } == {
        "target.py:1:7-1:15",
        "target.py:1:17-1:25",
        "target.py:2:1-4:2",
    }


@pytest.mark.usefixtures("_enable_timings")
def test_post_edit_preserves_findings_when_timings_are_enabled(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": violating_target.name},
    )

    assert (result.returncode, result.stdout) == (2, "")
    expected_finding = (
        "target.py:3:1-4:10: sample-error: "
        "Sample error check: name the exception instead of a bare `except:`"
    )
    assert [
        line
        for line in result.stderr.splitlines()
        if not line.startswith("rulepack timing ")
    ] == [expected_finding]


@pytest.mark.usefixtures("_enable_timings")
def test_post_edit_reports_all_phases_when_timings_are_enabled(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": violating_target.name},
    )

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
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": violating_target.name},
    )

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
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "note:" not in result.stderr


@pytest.mark.usefixtures(
    "violating_target", "_configure_project", "_write_personal_rule"
)
def test_hook_reports_personal_rule_when_user_rules_exist(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_event: str,
) -> None:
    result = run_hook(
        repository=lint_sandbox, event=hook_event, tool_input={"file_path": "target.py"}
    )

    assert result.returncode == 2
    assert "target.py:3:1-4:10: personal-error: Personal rule finding" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_conflicting_personal_rule")
def test_hook_uses_project_rule_when_personal_rule_shares_id(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "target.py:3:1-4:10: sample-error: Sample error check" in result.stderr
    assert "Personal rule finding" not in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_lint_ignores_personal_rules_when_user_rules_exist(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack(
        "lint",
        "--json",
        "--files",
        "target.py",
        working_directory=lint_sandbox,
    )

    assert result.returncode == 1
    assert "sample-error" in result.stdout
    assert "personal-error" not in result.stdout


@pytest.mark.usefixtures("violating_target")
def test_post_edit_reports_finding_when_file_violates_rule(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "target.py:3:1-4:10: sample-error" in result.stderr


def test_post_edit_checks_only_edited_file_when_other_file_has_exception(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    (lint_sandbox / "other.py").write_text(
        "# ast-grep-ignore: sample-error\n" + bare_except_source, encoding="utf-8"
    )
    (lint_sandbox / "target.py").write_text("value = 1\n", encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_post_edit_is_silent_when_repository_has_no_config(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": str(violating_target)},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_post_edit_is_silent_when_file_is_not_scanned(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    unscanned_target: Path,
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": str(unscanned_target)},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_personal_rule")
def test_post_edit_is_silent_when_hooks_are_disabled(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
    append_config: Callable[[str], None],
) -> None:
    append_config("[hooks]\nenabled = false\n")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": str(violating_target)},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_post_edit_warns_when_time_budget_expires(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    append_config: Callable[[str], None],
) -> None:
    append_config("[hooks]\ntimeout = 0.000001\n")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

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


@pytest.mark.usefixtures("violating_target")
def test_stop_reports_finding_when_changed_file_violates_rule(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert result.returncode == 2
    assert "sample-error" in result.stderr


@pytest.mark.usefixtures("violating_target")
def test_stop_is_silent_when_session_already_reported_findings(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    run_hook(repository=lint_sandbox, event="stop", session_id="one")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_stop_is_silent_when_repository_has_no_config(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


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
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / "rulepack.py").write_text("value = 1\n", encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "sample-error" in result.stderr


def test_post_edit_is_silent_when_nested_repo_has_no_config(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    nested = lint_sandbox / "nested"
    nested.mkdir()
    run_git(nested, "init")
    (nested / "target.py").write_text(bare_except_source, encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "nested/target.py"},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_stop_scans_tracked_edit_when_default_base_is_missing(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    commit: Callable[..., None],
    bare_except_source: str,
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    commit(lint_sandbox)
    run_git(lint_sandbox, "branch", "-m", "other")
    (lint_sandbox / "HEAD").touch()
    target.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert result.returncode == 2
    assert "sample-error" in result.stderr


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
    assert "first.py:3:1-4:10: sample-error" in result.stderr
    assert "renamed file.py:3:1-4:10: sample-error" in result.stderr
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
    assert "target.py:3:1-4:10: sample-error" in result.stderr


@pytest.mark.usefixtures("violating_target")
def test_post_edit_warns_when_lint_cannot_run(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    append_config: Callable[[str], None],
) -> None:
    append_config('[sources.team]\npath = "missing"\n')
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'packs = ["team/core"]\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert "has no packs.toml" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_broken_rule")
def test_post_edit_reports_the_ast_grep_error_when_a_rule_is_broken(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "broken.yml" in result.stderr


def test_post_edit_is_silent_when_the_file_is_outside_the_workspace(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    tmp_path: Path,
    bare_except_source: str,
) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": str(outside)},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_stop_reports_a_finding_again_when_it_returns_after_a_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
    bare_except_source: str,
) -> None:
    run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text("value = 1\n", encoding="utf-8")
    fixed = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (fixed.returncode, fixed.stdout, fixed.stderr) == QUIET
    assert result.returncode == 2
    assert "sample-error" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_post_edit_ignores_an_empty_document_when_it_is_in_a_personal_rule_file(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    user_home: Path,
) -> None:
    rule = user_home / ".config/rulepack/lint/rules/personal-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "\n---\n", encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "personal-error" in result.stderr


@pytest.mark.usefixtures("violating_target", "_write_personal_rule")
def test_post_edit_warns_when_a_personal_rule_has_no_id(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    user_home: Path,
) -> None:
    rule = user_home / ".config/rulepack/lint/rules/personal-error.yml"
    rule.write_text("message: No id\n", encoding="utf-8")

    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert (
        "personal-error.yml: every rule document needs a non-empty string id"
        in result.stderr
    )


def test_lint_does_not_start_when_the_time_budget_is_already_spent(
    lint_sandbox: Path,
) -> None:
    config = resolve_config(start=lint_sandbox)

    with pytest.raises(subprocess.TimeoutExpired, match="'rulepack lint' timed out"):
        lint_within_budget(config=config, arguments=[], started=-math.inf)


@pytest.mark.usefixtures("_stage_scan_files")
def test_post_edit_skips_root_file_when_globstar_matches_zero_directories(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        tool_input={"file_path": "generated.py"},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_stage_scan_files")
def test_post_edit_reports_nested_file_when_single_star_excludes_direct_children(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        tool_input={"file_path": "src/sub/bad.py"},
    )

    assert result.returncode == 2
    assert "bad.py:1:1" in result.stderr


def test_stop_is_silent_when_stop_hook_active_after_partial_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )
    two_finding_target.write_text("print(1)\n", encoding="utf-8")

    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=True,
    )

    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET


def test_stop_reports_remaining_findings_when_a_fresh_turn_starts(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )
    two_finding_target.write_text("print(1)\n", encoding="utf-8")
    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=True,
    )

    fresh_turn = run_hook(
        repository=lint_sandbox,
        event="stop",
        session_id="one",
        stop_hook_active=False,
    )

    assert first.returncode == 2
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    assert fresh_turn.returncode == 2
    assert "sample-warning" in fresh_turn.stderr
    assert "sample-error" not in fresh_turn.stderr


def test_stop_is_silent_when_cursor_loop_count_is_positive_after_partial_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(repository=lint_sandbox, event="stop", loop_count=0)
    two_finding_target.write_text("print(1)\n", encoding="utf-8")

    continued = run_hook(repository=lint_sandbox, event="stop", loop_count=1)

    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET


@pytest.mark.usefixtures("violating_target")
def test_stop_reports_gemini_after_agent_findings_when_not_a_continuation(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    inactive_stop_flag: dict[str, object],
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-session",
        prompt="Fix the lint issues.",
        prompt_response="Done.",
        **inactive_stop_flag,
    )

    assert result.returncode == 2
    assert "sample-error" in result.stderr


def test_stop_is_silent_for_gemini_after_agent_when_stop_hook_active_after_partial_fix(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    two_finding_target: Path,
) -> None:
    first = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-session",
        prompt="Fix the lint issues.",
        prompt_response="Attempt 1.",
        stop_hook_active=False,
    )
    two_finding_target.write_text("print(1)\n", encoding="utf-8")

    continued = run_hook(
        repository=lint_sandbox,
        event="stop",
        hook_event_name="AfterAgent",
        session_id="gemini-session",
        prompt="Fix the lint issues.",
        prompt_response="Attempt 2.",
        stop_hook_active=True,
    )

    assert first.returncode == 2
    assert "sample-error" in first.stderr
    assert "sample-warning" in first.stderr
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
