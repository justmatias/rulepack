import json
import subprocess
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.lint import StepResult
from tests import run_command

pytestmark = [
    pytest.mark.slow,
    pytest.mark.usefixtures("_clear_python_import_environment"),
]


def test_cli_exit_codes_when_run_against_frozen_consumer(
    installed_wheel_executable: str, frozen_consumer: Path
) -> None:
    clean = run_command(
        [installed_wheel_executable, "lint", "--files", "clean.py"],
        frozen_consumer,
    )
    assert clean.returncode == 0, clean.stderr

    findings = run_command(
        [installed_wheel_executable, "lint"],
        frozen_consumer,
    )
    assert findings.returncode == 1, findings.stderr

    usage_error = run_command(
        [installed_wheel_executable, "lint", "--unknown-flag"],
        frozen_consumer,
    )
    assert usage_error.returncode == 2

    (frozen_consumer / ".rulepack.toml").write_text(
        'unknown_key = "boom"\n', encoding="utf-8"
    )
    config_error = run_command(
        [installed_wheel_executable, "lint"],
        frozen_consumer,
    )
    assert config_error.returncode == 2


def test_lint_json_contract_when_run_against_frozen_consumer(
    installed_wheel_executable: str, frozen_consumer: Path
) -> None:
    clean = run_command(
        [installed_wheel_executable, "lint", "--json", "--files", "clean.py"],
        frozen_consumer,
    )
    assert clean.returncode == 0, clean.stderr
    assert json.loads(clean.stdout) == {
        "scan": {"ok": True, "skipped": None, "findings": []}
    }
    clean_report = TypeAdapter(dict[str, StepResult]).validate_json(clean.stdout)
    assert clean_report["scan"] == StepResult(ok=True)

    failing = run_command(
        [installed_wheel_executable, "lint", "--json-details"],
        frozen_consumer,
    )
    assert failing.returncode == 1, failing.stderr
    assert json.loads(failing.stdout) == {
        "scan": {
            "ok": False,
            "skipped": None,
            "findings": [
                {
                    "file": "violating.py",
                    "line": 4,
                    "rule": "sample-error",
                    "severity": "error",
                    "message": (
                        "Sample error check: name the exception instead of a "
                        "bare `except:`"
                    ),
                    "column": 5,
                    "end_line": 5,
                    "end_column": 20,
                    "note": None,
                }
            ],
        }
    }
    failing_report = TypeAdapter(dict[str, StepResult]).validate_json(failing.stdout)
    assert not failing_report["scan"].ok
    assert [finding.rule for finding in failing_report["scan"].findings] == [
        "sample-error"
    ]


def test_lint_sarif_contract_when_run_against_frozen_consumer(
    *, installed_wheel_executable: str, frozen_consumer: Path, tmp_path: Path
) -> None:
    clean_sarif = tmp_path / "clean.sarif"
    clean = run_command(
        [
            installed_wheel_executable,
            "lint",
            "--sarif",
            str(clean_sarif),
            "--files",
            "clean.py",
        ],
        frozen_consumer,
    )
    assert clean.returncode == 0, clean.stderr
    clean_payload = json.loads(clean_sarif.read_text(encoding="utf-8"))
    assert clean_payload["version"] == "2.1.0"
    assert clean_payload["runs"][0]["tool"]["driver"]["name"] == "ast-grep"
    assert clean_payload["runs"][0]["results"] == []

    failing_sarif = tmp_path / "failing.sarif"
    failing = run_command(
        [installed_wheel_executable, "lint", "--sarif", str(failing_sarif)],
        frozen_consumer,
    )
    assert failing.returncode == 1, failing.stderr
    failing_payload = json.loads(failing_sarif.read_text(encoding="utf-8"))
    assert failing_payload["version"] == "2.1.0"
    results = failing_payload["runs"][0]["results"]
    assert len(results) == 1
    result = results[0]
    assert result["ruleId"] == "sample-error"
    assert result["level"] == "error"
    assert "bare `except:`" in result["message"]["text"]
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "violating.py"
    assert location["region"]["startLine"] == 4


def test_hook_post_edit_payload_when_run_against_frozen_consumer(
    *, installed_wheel_executable: str, frozen_consumer: Path, tmp_path: Path
) -> None:
    clean = subprocess.run(
        [installed_wheel_executable, "hook", "post-edit"],
        cwd=tmp_path,
        input=json.dumps({
            "cwd": str(frozen_consumer),
            "tool_input": {"file_path": "clean.py"},
        }),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (clean.returncode, clean.stdout, clean.stderr) == (0, "", "")

    violating = subprocess.run(
        [installed_wheel_executable, "hook", "post-edit"],
        cwd=tmp_path,
        input=json.dumps({
            "cwd": str(frozen_consumer),
            "tool_input": {"file_path": "violating.py"},
        }),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (violating.returncode, violating.stdout) == (2, "")
    expected_diagnostic = (
        "violating.py:4:5-5:20: sample-error: "
        "Sample error check: name the exception instead of a bare `except:`"
    )
    assert violating.stderr.splitlines() == [expected_diagnostic]


def test_hook_stop_payload_when_run_against_frozen_consumer(
    *, installed_wheel_executable: str, frozen_consumer: Path, tmp_path: Path
) -> None:
    (frozen_consumer / "new_violation.py").write_text(
        (frozen_consumer / "violating.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    reported = subprocess.run(
        [installed_wheel_executable, "hook", "stop"],
        cwd=tmp_path,
        input=json.dumps({
            "cwd": str(frozen_consumer),
            "session_id": "compat-session",
            "stop_hook_active": False,
        }),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (reported.returncode, reported.stdout) == (2, "")
    assert "new_violation.py:4:5-5:20: sample-error:" in reported.stderr

    continuation = subprocess.run(
        [installed_wheel_executable, "hook", "stop"],
        cwd=tmp_path,
        input=json.dumps({
            "cwd": str(frozen_consumer),
            "session_id": "compat-session",
            "stop_hook_active": True,
        }),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (continuation.returncode, continuation.stdout, continuation.stderr) == (
        0,
        "",
        "",
    )
