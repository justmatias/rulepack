import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.hook.state import MAX_TRACKED_FILES
from tests.cli.helpers import SharedRuleIdCase
from tests.helpers import point_origin_head_at

from .helpers import QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_is_silent_when_session_already_reported_findings(
    lint_sandbox: Path,
    run_hook_process: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """Uses processes to prove that the report history survives between them."""
    first = run_hook_process(repository=lint_sandbox, event="stop", session_id="one")
    assert (first.returncode, first.stdout) == (2, "")
    assert "sample-error" in first.stderr

    result = run_hook_process(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
def test_stop_is_silent_when_repository_has_no_config(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (result.returncode, result.stdout, result.stderr) == QUIET


def test_stop_scans_tracked_edit_when_a_file_is_named_head(
    *,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    commit: Callable[..., None],
    bare_except_source: str,
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("value = 1\n", encoding="utf-8")
    commit(lint_sandbox)
    (lint_sandbox / "HEAD").touch()
    target.write_text(bare_except_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert result.returncode == 2
    assert "sample-error" in result.stderr


@pytest.mark.usefixtures("_commit_warning_on_origin_develop")
def test_stop_reports_an_uncommitted_edit_when_it_restores_the_base_branch(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    commit: Callable[..., None],
) -> None:
    point_origin_head_at(lint_sandbox, "develop")
    warning_source = violating_target.read_text(encoding="utf-8")
    violating_target.write_text("value = 1\n", encoding="utf-8")
    commit(lint_sandbox, "fix warning on feature")
    before = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text(warning_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (before.returncode, before.stdout, before.stderr) == QUIET
    assert result.returncode == 2
    assert "sample-warning" in result.stderr


@pytest.mark.usefixtures("_write_javascript_violation")
def test_stop_keeps_the_history_of_a_file_when_no_rule_applies_to_it(
    *,
    lint_sandbox: Path,
    javascript_rule: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    first = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    rule = javascript_rule.read_text(encoding="utf-8")
    javascript_rule.unlink()
    without_rule = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    javascript_rule.write_text(rule, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert first.returncode == 2
    assert "no-console-log" in first.stderr
    assert (without_rule.returncode, without_rule.stderr) == (0, "")
    assert (result.returncode, result.stdout, result.stderr) == QUIET


@pytest.mark.usefixtures("_write_violating_target")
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


def test_stop_reports_new_findings_when_a_fresh_turn_starts(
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
    two_finding_target.write_text("print(1)\nprint(2)\n", encoding="utf-8")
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
    assert "target.py:2 sample-warning:" in fresh_turn.stderr
    assert "target.py:1 " not in fresh_turn.stderr
    assert "sample-error" not in fresh_turn.stderr


def test_stop_reports_omitted_and_new_findings_when_previous_report_was_bounded(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    for index in range(25):
        (lint_sandbox / f"file_{index:02}.py").write_text(
            "print(1)\n", encoding="utf-8"
        )
    first = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    assert "file_00.py" in first.stderr
    assert "file_24.py" not in first.stderr
    assert "omitted." in first.stderr
    assert "`rulepack lint --json --changed`" in first.stderr

    (lint_sandbox / "file_99.py").write_text("print(2)\n", encoding="utf-8")
    second = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert second.returncode == 2
    assert "file_00.py" not in second.stderr
    assert "file_24.py" in second.stderr
    assert "file_99.py" in second.stderr


def test_stop_advances_when_changed_files_exceed_session_capacity(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    for index in range(MAX_TRACKED_FILES + 1):
        (lint_sandbox / f"file{index:03}.py").write_text("print(1)\n", encoding="utf-8")
    first = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    assert "file000.py" in first.stderr
    assert "omitted." in first.stderr

    second = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    assert "file000.py" not in second.stderr
    assert "sample-warning" in second.stderr


def test_stop_resumes_a_repeated_rule_when_previous_report_was_bounded(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / "target.py").write_text("print(1)\n" * 600, encoding="utf-8")
    first = run_hook(repository=lint_sandbox, event="stop", session_id="long")
    assert "target.py:1 " in first.stderr
    assert "omitted." in first.stderr

    second = run_hook(repository=lint_sandbox, event="stop", session_id="long")

    assert second.returncode == 2
    assert "target.py:1 " not in second.stderr


@pytest.mark.usefixtures("_write_violating_target", "_write_broken_rule")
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


def test_stop_reports_scan_failure_when_a_local_rule_shares_an_id(
    *,
    run_hook_failure: Callable[..., None],
    shared_rule_id_case: SharedRuleIdCase,
    rule_failure: str,
) -> None:
    run_hook_failure(
        case=shared_rule_id_case,
        event="stop",
        expected_detail=rule_failure,
        session_id="shared-id",
    )


@pytest.mark.usefixtures("_write_violating_target", "_write_info_and_hint_rules")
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
