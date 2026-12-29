import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine.ast_grep.inspection import run_inspection
from rulepack.core.models.lint import EngineError


@pytest.mark.parametrize(
    ("process", "expected"),
    [
        pytest.param(
            subprocess.CompletedProcess(
                ["ast-grep"],
                0,
                "",
                "sg: entity|rule|no-print: finalSeverity=Warning\n"
                "sg: entity|rule|no-eval: finalSeverity=Error\n"
                "sg: summary|rule: effectiveRuleCount=2\n",
            ),
            {"no-print": "warning", "no-eval": "error"},
            id="stderr-lists-entity-rules",
        ),
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 0, "", ""),
            EngineError(messages=["ast-grep --inspect wrote no rule summary"]),
            id="writes-no-trace",
        ),
        pytest.param(
            subprocess.CompletedProcess(
                ["ast-grep"], 0, "", "sg: summary|file: scannedFileCount=0\n"
            ),
            EngineError(messages=["ast-grep --inspect wrote no rule summary"]),
            id="rule-summary-is-missing",
        ),
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 1, "", "bad sgconfig\n"),
            EngineError(messages=["bad sgconfig"]),
            id="exit-is-nonzero",
        ),
        pytest.param(
            subprocess.CompletedProcess(
                ["ast-grep"],
                0,
                "",
                "sg: entity|rule|no-print: severity=Warning\n"
                "sg: summary|rule: effectiveRuleCount=1\n",
            ),
            EngineError(
                messages=["ast-grep --inspect rule line lacks 'finalSeverity'"]
            ),
            id="final-severity-is-missing",
        ),
        pytest.param(
            subprocess.CompletedProcess(
                ["ast-grep"], 3221225781, "", "sg: summary|project: isProject=true\n"
            ),
            EngineError(messages=["ast-grep scan exited with code 3221225781"]),
            id="writes-nothing",
        ),
    ],
)
def test_run_inspection_returns_severities_or_an_engine_error_when_ast_grep_exits(
    *,
    patch_inspection_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
    process: subprocess.CompletedProcess[str],
    expected: dict[str, str] | EngineError,
) -> None:
    patch_inspection_run(process)

    outcome = run_inspection(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", enable_all=False
    )

    assert outcome == expected
