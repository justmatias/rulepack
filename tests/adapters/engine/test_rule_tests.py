import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine import run_rule_tests
from rulepack.core.errors import LintError, ToolNotFoundError
from rulepack.core.models.lint import EngineError, StepFailedError, StepSkipped
from rulepack.core.ports import RuleEngine
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST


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
    patch_run_tool: Callable[[str, subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
    process: subprocess.CompletedProcess[str],
    expected: list[str] | EngineError,
) -> None:
    patch_run_tool("rule_tests", process)

    outcome = run_rule_tests(sgconfig=tmp_path / "sgconfig.yml", root=tmp_path)

    assert outcome == expected


def test_run_local_rule_tests_reports_the_exit_code_when_ast_grep_writes_nothing(
    *,
    source_work: Path,
    rule_engine: RuleEngine,
    patch_run_tool: Callable[[str, subprocess.CompletedProcess[str]], None],
) -> None:
    patch_run_tool(
        "rule_tests", subprocess.CompletedProcess(["ast-grep"], 3221225781, "", "")
    )

    with pytest.raises(LintError, match=r"^ast-grep test exited with code 3221225781$"):
        rule_engine.run_local_rule_tests(
            root=source_work, checks_dir=source_work / "lint"
        )


def test_source_rule_tests_fail_when_custom_test_dir_examples_are_inverted(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    custom_tests = source_work / "lint" / "custom-tests"
    custom_tests.mkdir()
    (custom_tests / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n  - testDir: custom-tests\n",
        encoding="utf-8",
    )
    source = rule_engine.discover_source_checks(root=source_work)

    result = source.run_rule_tests(root=source_work)

    assert isinstance(result, StepFailedError)
    assert "sample-error" in result.messages[0]


def test_source_rule_tests_fail_when_disabled_rule_examples_are_inverted(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    rule_file = source_work / "lint" / "rules" / "sample-error.yml"
    rule_file.write_text(
        rule_file.read_text(encoding="utf-8").replace(
            "severity: error", "severity: off"
        ),
        encoding="utf-8",
    )
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
    source = rule_engine.discover_source_checks(root=source_work)

    result = source.run_rule_tests(root=source_work)

    assert isinstance(result, StepFailedError)
    assert "sample-error" in result.messages[0]


def test_source_rule_tests_fail_when_a_configured_test_folder_is_missing(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n"
        "testConfigs:\n  - testDir: rule-tests\n  - testDir: missing-tests\n",
        encoding="utf-8",
    )
    source = rule_engine.discover_source_checks(root=source_work)

    with pytest.raises(LintError, match="missing-tests"):
        source.run_rule_tests(root=source_work)


@pytest.mark.usefixtures("_hide_ast_grep")
def test_source_rule_tests_fail_when_ast_grep_is_missing(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work)

    with pytest.raises(ToolNotFoundError, match="'ast-grep' was not found"):
        source.run_rule_tests(root=source_work)


def test_source_rule_tests_are_skipped_when_source_has_no_checks_or_tests(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=tmp_path)

    assert source.run_rule_tests(root=tmp_path) == StepSkipped(
        reason="no local rule tests found"
    )
