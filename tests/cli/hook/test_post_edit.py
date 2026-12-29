from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand


def test_post_edit_reports_distinct_ranges_when_matches_share_a_line(
    lint_sandbox: Path, run_hook_process: RunCommand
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
    violating_target: Path, run_post_edit: RunCommand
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
    violating_target: Path, run_post_edit: RunCommand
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
    violating_target: Path, run_post_edit: RunCommand
) -> None:
    result = run_post_edit(violating_target.name)

    assert result.returncode == 2
    assert "rulepack timing " not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_payload_is_malformed(
    lint_sandbox: Path, run_hook: RunCommand
) -> None:
    result = run_hook(
        repository=lint_sandbox, event="post-edit", tool_input="target.py"
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert "validation error" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_set_invalid_git_timeout")
def test_hook_warns_and_stays_open_when_a_setting_is_invalid(
    *,
    hook_event: str,
    lint_sandbox: Path,
    run_hook_process: RunCommand,
) -> None:
    result = run_hook_process(
        repository=lint_sandbox, event=hook_event, tool_input={"file_path": "target.py"}
    )

    assert (result.returncode, result.stdout) == (0, "")
    assert "scan incomplete: RULEPACK_GIT_TIMEOUT:" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_lint_cannot_run(
    *,
    lint_sandbox: Path,
    run_post_edit: RunCommand,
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
    run_post_edit: RunCommand,
) -> None:
    result = run_post_edit()

    assert result.returncode == 2
    assert "broken.yml" in result.stderr
