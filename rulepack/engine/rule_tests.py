from pathlib import Path

from .outcome import RuleTestResult
from .process import find_tool, run_tool


def run_rule_tests(*, sgconfig: Path, root: Path) -> RuleTestResult:
    """Run ast-grep rule tests without snapshot assertions."""
    command = [
        find_tool("ast-grep"),
        "test",
        "-c",
        str(sgconfig),
        "--skip-snapshot-tests",
        "--include-off",
        "--follow",
    ]
    completed = run_tool(command=command, root=root)
    return RuleTestResult(
        ok=completed.returncode == 0,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
