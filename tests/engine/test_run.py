import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.engine import EngineError, find_tool, parse_inspection
from rulepack.engine.run import run_tool


def test_find_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(find_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


@pytest.mark.usefixtures("_patch_tool_directories")
def test_find_tool_returns_the_tool_on_path_when_none_is_bundled(
    tool_directory: Path,
) -> None:
    tool = tool_directory / "ast-grep.exe"
    tool.touch(mode=0o755)

    assert Path(find_tool("ast-grep.exe")) == tool


def test_parse_inspection_returns_severities_by_rule_id_when_stderr_lists_entity_rules() -> (
    None
):
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr=(
            "sg: entity|rule|no-print: finalSeverity=Warning\n"
            "sg: entity|rule|no-eval: finalSeverity=Error\n"
            "sg: summary|rule: effectiveRuleCount=2\n"
        ),
    )

    assert parse_inspection(completed) == {"no-print": "warning", "no-eval": "error"}


def test_parse_inspection_returns_engine_error_when_exit_is_nonzero() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=1,
        stdout="",
        stderr="bad sgconfig\n",
    )

    assert parse_inspection(completed) == EngineError(messages=["bad sgconfig"])


def test_parse_inspection_names_the_tool_and_exit_code_when_stderr_is_empty() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=3221225781,
        stdout="",
        stderr="\n",
    )

    assert parse_inspection(completed) == EngineError(
        messages=["ast-grep exited with code 3221225781"]
    )


def test_run_tool_passes_the_runtime_path_when_a_child_starts(
    *,
    expected_tool_path: str | None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: dict[str, object] = {}

    def fake_run(
        command: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_tool(command=["ast-grep"], root=tmp_path)

    environment = captured["env"]
    if expected_tool_path is None:
        assert environment is None
    else:
        assert isinstance(environment, dict)
        assert environment["PATH"] == expected_tool_path


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="VCRUNTIME140.dll is a Windows loader dependency",
)
@pytest.mark.usefixtures("_limit_path_to_system32")
def test_run_tool_starts_bundled_ast_grep_when_system32_lacks_the_runtime(
    tmp_path: Path,
) -> None:
    completed = run_tool(command=[find_tool("ast-grep"), "--version"], root=tmp_path)

    assert completed.returncode == 0
    assert completed.stdout.startswith("ast-grep ")
    assert completed.stderr == ""


def test_parse_inspection_returns_engine_error_when_summary_is_unrecognized() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr="sg: entity|rule|no-print: finalSeverity=Warning\n",
    )

    outcome = parse_inspection(completed)
    assert isinstance(outcome, EngineError)
    assert "unrecognized ast-grep --inspect output" in outcome.messages[0]
