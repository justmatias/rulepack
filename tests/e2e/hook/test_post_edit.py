import pytest

from tests.e2e.helpers import RunCommand

from .helpers import HookProject


def test_post_edit_reports_distinct_ranges_when_matches_share_a_line(
    hook_project: HookProject,
) -> None:
    """Uses a process to prove the hook's real stdin, stderr and exit code."""
    (hook_project.root / "target.py").write_bytes(
        '"é😀"; print(1); print(2)\r\nprint(\r\n    "é😀"\r\n)\r\n'.encode()
    )

    result = hook_project.hook_process(
        "post-edit",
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
def test_post_edit_reports_all_phases_when_timings_are_enabled(
    hook_project: HookProject,
) -> None:
    result = hook_project.post_edit()

    assert (result.returncode, result.stdout) == (2, "")
    lines = result.stderr.splitlines()
    assert [line for line in lines if not line.startswith("rulepack timing ")] == [
        (
            "target.py:3 sample-error: "
            "Sample error check: name the exception instead of a bare `except:`"
        )
    ]
    timings = [
        line.removeprefix("rulepack timing ").split()
        for line in lines
        if line.startswith("rulepack timing ")
    ]
    assert sorted(phase for phase, _ in timings) == [
        "config",
        "engine",
        "merged_config",
        "packs",
    ]
    assert all(float(milliseconds) >= 0 for _, milliseconds in timings)


@pytest.mark.usefixtures("_write_violating_target", "_unset_timings")
def test_post_edit_omits_timing_phases_when_timings_are_unset(
    hook_project: HookProject,
) -> None:
    result = hook_project.post_edit()

    assert result.returncode == 2
    assert "rulepack timing " not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_payload_is_malformed(
    hook_project: HookProject,
) -> None:
    result = hook_project.hook(event="post-edit", tool_input="target.py")

    assert (result.returncode, result.stdout) == (0, "")
    assert "validation error" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_set_invalid_git_timeout")
def test_hook_warns_and_stays_open_when_a_setting_is_invalid(
    hook_project: HookProject, hook_event: str
) -> None:
    result = hook_project.hook(event=hook_event, tool_input={"file_path": "target.py"})

    assert (result.returncode, result.stdout) == (0, "")
    assert "scan incomplete: RULEPACK_GIT_TIMEOUT:" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_warns_when_lint_cannot_run(hook_project: HookProject) -> None:
    hook_project.write_text(
        ".rulepack.toml",
        'packs = ["team/core"]\n'
        + hook_project.read_text(".rulepack.toml")
        + '\n[sources.team]\npath = "missing"\n',
    )

    result = hook_project.post_edit()

    assert (result.returncode, result.stdout) == (0, "")
    assert "has no packs.toml" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_write_broken_rule")
def test_post_edit_reports_the_ast_grep_error_when_a_rule_is_broken(
    hook_project: HookProject,
) -> None:
    result = hook_project.post_edit()

    assert result.returncode == 2
    assert "broken.yml" in result.stderr


@pytest.mark.usefixtures("_feed_undecodable_payload")
def test_post_edit_stays_fail_open_when_stdin_cannot_be_decoded(
    run_rulepack: RunCommand,
) -> None:
    result = run_rulepack("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "rulepack hook: scan incomplete: 'utf-8' codec" in result.stderr


@pytest.mark.usefixtures("_write_violating_target", "_make_ast_grep_unlaunchable")
def test_post_edit_stays_fail_open_when_ast_grep_cannot_launch(
    hook_project: HookProject,
) -> None:
    result = hook_project.post_edit()

    assert result.returncode == 0
    assert result.stdout == ""
    assert "rulepack hook: scan incomplete:" in result.stderr
    assert "unlaunchable-ast-grep" in result.stderr
