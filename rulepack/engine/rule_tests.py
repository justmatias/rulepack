from pathlib import Path

from rulepack.core.models.lint import EngineError

from .process import describe_exit, locate_tool, run_tool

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
