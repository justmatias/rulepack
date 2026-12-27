import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            ("_append_new_violation", ["target.py:8"]), id="edit-adds-another-finding"
        ),
        pytest.param(("_write_violating_target", ["target.py:3"]), id="file-is-new"),
    ],
)
def test_post_edit_reports_only_findings_from_the_edit_when_the_file_has_history(
    *,
    request: pytest.FixtureRequest,
    lint_sandbox: Path,
    edit_payload: dict[str, object],
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    case: tuple[str, list[str]],
) -> None:
    setup, reported = case
    request.getfixturevalue(setup)
    result = run_hook(repository=lint_sandbox, event="post-edit", **edit_payload)

    assert result.returncode == 2
    assert [line.split()[0] for line in result.stderr.splitlines()] == reported


@pytest.mark.usefixtures("_commit_on_earlier_branch", "_write_uncommitted_print")
def test_stop_omits_earlier_branch_commit_when_reporting_uncommitted_edit(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_hook(repository=lint_sandbox, event="stop", session_id="branch")

    assert result.returncode == 2
    assert "current.py" in result.stderr
    assert "earlier.py" not in result.stderr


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
