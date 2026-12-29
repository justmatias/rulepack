from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.engine import EngineError, Finding
from rulepack.lint import (
    LintRun,
    StepFailedError,
    StepFailedFindings,
    StepPassed,
    run_lint_scan,
)
from rulepack.lint.scan import judge_scan


@pytest.mark.usefixtures("_patch_tool_directories")
def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    lint_sandbox: Path,
) -> None:
    result = run_lint_scan(LintRun(config=resolve_config(start=lint_sandbox))).step

    assert isinstance(result, StepFailedError)
    assert "'ast-grep' was not found" in result.messages[0]


def test_scan_passes_when_it_found_nothing() -> None:
    assert judge_scan([]) == StepPassed()


def test_scan_fails_when_it_found_a_finding_at_any_severity(
    finding_at_each_severity: Finding,
) -> None:
    result = judge_scan([finding_at_each_severity])

    assert result == StepFailedFindings(findings=[finding_at_each_severity])


def test_scan_fails_with_the_engine_messages_when_ast_grep_errors() -> None:
    result = judge_scan(EngineError(messages=["error: bad rule"]))

    assert result == StepFailedError(messages=["error: bad rule"])
