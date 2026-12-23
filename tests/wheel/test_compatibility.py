import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import run_command
from tests.wheel.conftest import LintCase

pytestmark = [
    pytest.mark.slow,
    pytest.mark.usefixtures("_clear_python_import_environment"),
]

MESSAGE = "Sample error check: name the exception instead of a bare `except:`"


def test_lint_keeps_its_exit_code_when_run_against_released_files(
    *,
    installed_wheel_executable: str,
    frozen_consumer: Path,
    lint_case: LintCase,
) -> None:
    completed = run_command(
        [installed_wheel_executable, "lint", *lint_case.arguments], frozen_consumer
    )
    assert completed.returncode == lint_case.exit_code, completed.stderr


@pytest.mark.usefixtures("_write_unknown_config_key")
def test_lint_exits_2_when_the_config_has_an_unknown_key(
    installed_wheel_executable: str, frozen_consumer: Path
) -> None:
    completed = run_command([installed_wheel_executable, "lint"], frozen_consumer)
    assert completed.returncode == 2, completed.stderr


def test_lint_json_keeps_its_shape_when_the_scan_is_clean(
    installed_wheel_executable: str, frozen_consumer: Path
) -> None:
    completed = run_command(
        [installed_wheel_executable, "lint", "--json", "clean.py"], frozen_consumer
    )
    assert json.loads(completed.stdout) == {
        "scan": {"ok": True, "skipped": None, "findings": []}
    }


def test_lint_json_keeps_its_finding_fields_when_a_rule_fires(
    installed_wheel_executable: str, frozen_consumer: Path
) -> None:
    completed = run_command(
        [installed_wheel_executable, "lint", "--json"], frozen_consumer
    )
    assert json.loads(completed.stdout) == {
        "scan": {
            "ok": False,
            "skipped": None,
            "findings": [
                {
                    "file": "violating.py",
                    "line": 4,
                    "rule": "sample-error",
                    "severity": "error",
                    "message": MESSAGE,
                    "column": 5,
                    "end_line": 5,
                    "end_column": 20,
                    "note": None,
                }
            ],
        }
    }


def test_post_edit_hook_is_silent_when_the_edited_file_is_clean(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_hook("post-edit", tool_input={"file_path": "clean.py"})
    assert (completed.returncode, completed.stdout, completed.stderr) == (0, "", "")


def test_post_edit_hook_reports_on_stderr_when_the_edited_file_has_a_violation(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_hook("post-edit", tool_input={"file_path": "violating.py"})
    assert (completed.returncode, completed.stdout) == (2, "")
    assert completed.stderr.splitlines() == [
        f"violating.py sample-error: {MESSAGE}. Lines 4:5-5:20."
    ]


def test_stop_hook_reports_on_stderr_when_changed_files_have_a_violation(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_hook("stop", session_id="compat", stop_hook_active=False)
    assert (completed.returncode, completed.stdout) == (2, "")
    assert "violating.py sample-error:" in completed.stderr


def test_stop_hook_is_silent_when_it_already_continued_the_agent(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_hook("stop", session_id="compat", stop_hook_active=True)
    assert (completed.returncode, completed.stdout, completed.stderr) == (0, "", "")
