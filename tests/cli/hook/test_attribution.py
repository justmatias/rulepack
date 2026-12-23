import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.mark.usefixtures("_append_new_violation")
def test_post_edit_omits_preexisting_finding_when_edit_adds_another(
    *,
    lint_sandbox: Path,
    edit_payload: dict[str, object],
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=lint_sandbox, event="post-edit", **edit_payload)

    assert result.returncode == 2
    assert "8:1-9:10" in result.stderr
    assert "3:1-4:10" not in result.stderr


@pytest.mark.usefixtures("_write_violating_target")
def test_post_edit_reports_every_finding_when_file_is_new(
    *,
    lint_sandbox: Path,
    edit_payload: dict[str, object],
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_hook(repository=lint_sandbox, event="post-edit", **edit_payload)

    assert result.returncode == 2
    assert "3:1-4:10" in result.stderr


@pytest.mark.usefixtures("_append_new_violation")
def test_lint_reports_preexisting_finding_when_hooks_omit_it(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack("lint", working_directory=lint_sandbox)

    assert result.returncode == 1
    assert result.stdout.count("sample-error") == 2


@pytest.mark.usefixtures("_commit_on_earlier_branch", "_write_uncommitted_print")
def test_stop_omits_earlier_branch_commit_when_reporting_uncommitted_edit(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="branch")

    assert result.returncode == 2
    assert "current.py" in result.stderr
    assert "earlier.py" not in result.stderr


@pytest.mark.usefixtures("_commit_on_earlier_branch", "_write_uncommitted_print")
def test_lint_changed_reports_earlier_branch_commit_when_hooks_omit_it(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack("lint", "--changed", working_directory=lint_sandbox)

    assert result.returncode == 1
    assert "earlier.py" in result.stdout
    assert "current.py" in result.stdout


@pytest.mark.usefixtures("_write_dirty_violation")
def test_stop_lists_observed_edit_first_when_starting_tree_is_dirty(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / "edited.py").write_text("print('session')\n", encoding="utf-8")
    post_edit = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        session_id="dirty-tree",
        tool_input={"file_path": "edited.py"},
    )
    assert post_edit.stderr == ""

    result = run_hook(repository=lint_sandbox, event="stop", session_id="dirty-tree")

    assert result.returncode == 2
    lines = result.stderr.strip().splitlines()
    assert [line.split(" ", 1)[0] for line in lines] == ["edited.py", "dirty.py"]


@pytest.mark.usefixtures("_write_uncommitted_print")
def test_stop_reports_shell_edit_when_post_edit_never_saw_it(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="shell-only")

    assert result.returncode == 2
    assert "current.py" in result.stderr


def test_stop_reports_only_shell_edit_when_gemini_write_was_already_reported(
    *,
    lint_sandbox: Path,
    bare_except_source: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    created = lint_sandbox / "created.py"
    created.write_text(bare_except_source, encoding="utf-8")
    write_result = run_hook(
        repository=lint_sandbox,
        event="post-edit",
        session_id="gemini",
        tool_name="write_file",
        tool_input={"file_path": str(created)},
    )
    assert "created.py" in write_result.stderr
    (lint_sandbox / "shell.py").write_text("print('missed')\n", encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="gemini")

    assert result.returncode == 2
    assert "shell.py" in result.stderr
    assert "created.py" not in result.stderr
