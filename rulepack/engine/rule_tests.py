from pathlib import Path

from .outcome import RuleTestResult
from .process import locate_tool, run_tool


def run_rule_tests(*, sgconfig: Path, root: Path) -> RuleTestResult:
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
    return RuleTestResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
