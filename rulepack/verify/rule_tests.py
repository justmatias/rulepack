from pathlib import Path

from rulepack.config import ResolvedConfig
from rulepack.engine import RuleTestResult, describe_exit, run_rule_tests
from rulepack.lint import LintError, StepResult
from rulepack.sgconfig import (
    ChecksRoot,
    Sgconfig,
    list_rule_yaml,
    load_checks_root,
)

AST_GREP_TEST_FAILURE_EXIT = 4


def has_configured_test_cases(sgconfig: Sgconfig) -> bool:
    """Whether test directories are configured and either missing or non-empty.

    A missing configured `testDir` returns True so ast-grep reports the error
    instead of silently skipping the suite.
    """
    return any(
        not directory.is_dir() or list_rule_yaml(directory)
        for directory in sgconfig.list_test_directories()
    )


def collect_rule_test_diagnostics(result: RuleTestResult) -> list[str]:
    """Native ast-grep test output, preserving stdout and stderr when present."""
    diagnostics = [
        output.strip() for output in (result.stdout, result.stderr) if output.strip()
    ]
    return diagnostics or [
        describe_exit(subcommand="test", returncode=result.returncode)
    ]


def run_checks_rule_tests(*, checks_root: ChecksRoot | None, root: Path) -> StepResult:
    """Run ast-grep rule tests for `checks_root`."""
    if checks_root is None or not has_configured_test_cases(checks_root.sgconfig):
        return StepResult(ok=True, skipped="no local rule tests found")
    with checks_root.open_config() as sgconfig_path:
        result = run_rule_tests(sgconfig=sgconfig_path, root=root)
    if result.returncode == 0:
        return StepResult(ok=True)
    diagnostics = collect_rule_test_diagnostics(result)
    if result.returncode != AST_GREP_TEST_FAILURE_EXIT:
        raise LintError("\n".join(diagnostics))
    return StepResult(ok=False, messages=diagnostics)


def run_local_rule_tests(config: ResolvedConfig) -> StepResult:
    """Run only the project's local rule tests, never falling back to dependencies."""
    return run_checks_rule_tests(
        checks_root=load_checks_root(checks_dir=config.checks_dir),
        root=config.root,
    )
