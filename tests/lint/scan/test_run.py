from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.lint import LintRun, run_lint_scan


@pytest.mark.usefixtures("_patch_tool_directories")
def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    lint_sandbox: Path,
) -> None:
    result = run_lint_scan(LintRun(config=resolve_config(start=lint_sandbox))).step

    assert not result.ok
    assert "'ast-grep' was not found" in result.messages[0]
