import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine.ast_grep.rule_tests import run_rule_tests
from rulepack.core.models.lint import EngineError


@pytest.mark.parametrize(
    ("process", "expected"),
    [
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 0, "ok\n", ""),
            [],
            id="passes",
        ),
        pytest.param(
            subprocess.CompletedProcess(
                ["ast-grep"], 4, "1 test failed\n", "details\n"
            ),
            ["1 test failed", "details"],
            id="test-failure-with-output",
        ),
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 4, "", ""),
            ["ast-grep test exited with code 4"],
            id="test-failure-without-output",
        ),
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 2, "", "bad sgconfig\n"),
            EngineError(messages=["bad sgconfig"]),
            id="error-with-stderr",
        ),
        pytest.param(
            subprocess.CompletedProcess(["ast-grep"], 3221225781, "", ""),
            EngineError(messages=["ast-grep test exited with code 3221225781"]),
            id="error-without-output",
        ),
    ],
)
def test_run_rule_tests_returns_failures_or_an_engine_error_when_ast_grep_exits(
    *,
    patch_rule_tests_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
    process: subprocess.CompletedProcess[str],
    expected: list[str] | EngineError,
) -> None:
    patch_rule_tests_run(process)

    outcome = run_rule_tests(sgconfig=tmp_path / "sgconfig.yml", root=tmp_path)

    assert outcome == expected
