import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests import init_git_repository
from tests.cli.helpers import write_user_rule

from .helpers import QUIET


@pytest.mark.usefixtures("_write_all_severity_target")
def test_post_edit_reports_only_errors_when_file_has_mixed_severities(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        notes=True,
        tool_input={"file_path": "target.py"},
    )

    assert result.returncode == 2
    assert "sample-error" in result.stderr
    assert "sample-warning" not in result.stderr
    assert "sample-info" not in result.stderr
    assert "sample-hint" not in result.stderr
    assert "Info note" not in result.stderr
    assert "Hint note" not in result.stderr


@pytest.mark.usefixtures("_write_all_severity_target")
def test_stop_reports_errors_and_warnings_when_file_has_mixed_severities(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="mixed")

    assert result.returncode == 2
    assert "sample-error" in result.stderr
    assert "sample-warning" in result.stderr
    assert "sample-info" not in result.stderr
    assert "sample-hint" not in result.stderr


@pytest.mark.usefixtures("_write_repeated_warning_target")
def test_post_edit_defers_warnings_to_stop_when_no_error_matches(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="defer")

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "sample-warning" in stop.stderr


@pytest.mark.usefixtures("_write_low_severity_target")
def test_hooks_stay_silent_while_lint_fails_when_only_low_severities_match(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="low")
    lint = run_rulepack(
        "lint", "--json", "--files", "target.py", working_directory=lint_sandbox
    )

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert (stop.returncode, stop.stdout, stop.stderr) == QUIET
    assert lint.returncode == 1
    assert "sample-info" in lint.stdout
    assert "sample-hint" in lint.stdout


@pytest.mark.usefixtures("_write_all_severity_target")
def test_config_hook_severity_retains_full_feedback_when_set_to_hint(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    append_sandbox_config(
        '[hooks]\npost_edit_severity = "hint"\nstop_severity = "hint"\n'
    )

    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="full")

    for result in (post_edit, stop):
        assert result.returncode == 2
        assert "sample-error" in result.stderr
        assert "sample-warning" in result.stderr
        assert "sample-info" in result.stderr
        assert "sample-hint" in result.stderr


@pytest.mark.usefixtures("_write_low_severity_target")
def test_min_severity_flag_overrides_config_when_flag_and_config_conflict(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    append_sandbox_config: Callable[[str], None],
) -> None:
    append_sandbox_config(
        '[hooks]\npost_edit_severity = "error"\nstop_severity = "error"\n'
    )

    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        min_severity="hint",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        min_severity="hint",
        session_id="flag-override",
    )

    for result in (post_edit, stop):
        assert result.returncode == 2
        assert "sample-info" in result.stderr
        assert "sample-hint" in result.stderr


def test_pack_severity_override_defers_rule_when_downgraded_to_warning(
    *,
    path_consumer: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    bare_except_source: str,
) -> None:
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8")
        + '\n[pack_overrides.severity]\nsample-error = "warning"\n',
        encoding="utf-8",
    )
    init_git_repository(path_consumer)
    (path_consumer / "target.py").write_text(bare_except_source, encoding="utf-8")

    post_edit = run_hook(
        repository=path_consumer,
        event="post-edit",
        tool_input={"file_path": "target.py"},
    )
    stop = run_hook(repository=path_consumer, event="stop", session_id="override")

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "sample-error" in stop.stderr


def test_personal_warning_rule_defers_to_stop_when_project_has_no_config(
    *,
    lint_sandbox: Path,
    user_home: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_user_rule(
        user_home=user_home,
        lint_sandbox=lint_sandbox,
        rule_id="personal-warning",
        severity="warning",
    )
    (lint_sandbox / ".rulepack.toml").unlink()
    shutil.rmtree(lint_sandbox / "lint")

    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        tool_input={"file_path": violating_target.name},
    )
    stop = run_hook(repository=lint_sandbox, event="stop", session_id="personal")

    assert (post_edit.returncode, post_edit.stdout, post_edit.stderr) == QUIET
    assert stop.returncode == 2
    assert "personal-warning" in stop.stderr


def test_personal_hint_rule_is_reported_when_min_severity_is_hint(
    *,
    lint_sandbox: Path,
    user_home: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_user_rule(
        user_home=user_home,
        lint_sandbox=lint_sandbox,
        rule_id="personal-hint",
        severity="hint",
    )
    (lint_sandbox / ".rulepack.toml").unlink()
    shutil.rmtree(lint_sandbox / "lint")
    assert violating_target.is_file()

    default_stop = run_hook(
        repository=lint_sandbox, event="stop", session_id="personal-hint"
    )
    full_stop = run_hook(
        repository=lint_sandbox,
        event="stop",
        min_severity="hint",
        session_id="personal-hint",
    )

    assert (default_stop.returncode, default_stop.stdout, default_stop.stderr) == QUIET
    assert full_stop.returncode == 2
    assert "personal-hint" in full_stop.stderr


@pytest.mark.usefixtures("_write_broken_rule")
def test_stop_reports_the_ast_grep_error_when_a_rule_is_broken(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert violating_target.is_file()
    result = run_hook(repository=lint_sandbox, event="stop", session_id="broken")

    assert result.returncode == 2
    assert "broken.yml" in result.stderr


@pytest.mark.usefixtures("_write_info_and_hint_rules")
def test_stop_clears_marker_when_only_filtered_findings_remain(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    violating_target: Path,
    bare_except_source: str,
) -> None:
    first = run_hook(repository=lint_sandbox, event="stop", session_id="marker")
    violating_target.write_text("hint_call(1)\n", encoding="utf-8")
    filtered = run_hook(repository=lint_sandbox, event="stop", session_id="marker")
    violating_target.write_text(bare_except_source, encoding="utf-8")
    returned = run_hook(repository=lint_sandbox, event="stop", session_id="marker")

    assert first.returncode == 2
    assert (filtered.returncode, filtered.stdout, filtered.stderr) == QUIET
    assert returned.returncode == 2
    assert "sample-error" in returned.stderr


@pytest.mark.usefixtures("_write_repeated_warning_target")
def test_gemini_after_tool_adds_no_context_when_only_warnings_match(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        hook_event_name="AfterTool",
        session_id="gemini-session",
        tool_name="write_file",
        tool_input={"file_path": "target.py"},
    )

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_low_severity_target")
def test_gemini_after_agent_triggers_no_retry_when_only_low_severity_matches(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    payload = {
        "hook_event_name": "AfterAgent",
        "session_id": "gemini-low",
        "prompt": "Edit target.py.",
        "prompt_response": "Done.",
        "stop_hook_active": False,
    }
    result = run_hook(repository=lint_sandbox, event="stop", **payload)

    assert (result.returncode, result.stdout, result.stderr) == QUIET
