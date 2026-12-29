from pathlib import Path

from rulepack.core.errors import LintError
from rulepack.core.models.lint import (
    EngineError,
    StepFailedError,
    StepPassed,
    StepSkipped,
)

from .process import describe_exit, locate_tool, run_tool
from .sgconfig import ChecksRoot, list_rule_yaml

AST_GREP_TEST_FAILURE_EXIT = 4


def run_rule_tests(*, sgconfig: Path, root: Path) -> list[str] | EngineError:
    """Run ast-grep rule tests without snapshot assertions."""
    command = [
        locate_tool("ast-grep"),
        "test",
        "-c",
        str(sgconfig),
        "--skip-snapshot-tests",
        "--include-off",
        "--follow",
    ]
    completed = run_tool(command=command, root=root)
    if completed.returncode == 0:
        return []
    diagnostics = [
        output.strip()
        for output in (completed.stdout, completed.stderr)
        if output.strip()
    ] or [describe_exit(subcommand="test", returncode=completed.returncode)]
    if completed.returncode == AST_GREP_TEST_FAILURE_EXIT:
        return diagnostics
    return EngineError(messages=diagnostics)


def run_checks_rule_tests(
    *, checks_root: ChecksRoot | None, root: Path
) -> StepPassed | StepSkipped | StepFailedError:
    """Run ast-grep rule tests for `checks_root`."""
    # A missing configured `testDir` still runs so ast-grep reports the error.
    if checks_root is None or not any(
        not directory.is_dir() or list_rule_yaml(directory)
        for directory in checks_root.sgconfig.list_test_directories()
    ):
        return StepSkipped(reason="no local rule tests found")
    with checks_root.open_config() as sgconfig_path:
        outcome = run_rule_tests(sgconfig=sgconfig_path, root=root)
    if isinstance(outcome, EngineError):
        raise LintError("\n".join(outcome.messages))
    return StepFailedError(messages=outcome) if outcome else StepPassed()
