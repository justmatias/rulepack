import contextlib
import tempfile
from collections.abc import Generator
from pathlib import Path

from rulepack.config import ResolvedConfig
from rulepack.engine import RuleTestResult, ToolNotFoundError, run_rule_tests
from rulepack.lint import LintError, StepResult
from rulepack.sgconfig import ChecksRoot, Sgconfig, list_rule_yaml, load_checks_root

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
    return diagnostics or ["ast-grep test failed"]


@contextlib.contextmanager
def open_checks_sgconfig(
    sgconfig_path: Path | None, sgconfig: Sgconfig
) -> Generator[Path, None, None]:
    """Yield the explicit sgconfig path, or a temporary one for conventional layouts."""
    if sgconfig_path is not None:
        yield sgconfig_path
        return
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        path = Path(directory) / "sgconfig.yml"
        path.write_text(sgconfig.dump_yaml(), encoding="utf-8")
        yield path


def run_checks_rule_tests(*, checks_root: ChecksRoot, root: Path) -> StepResult:
    """Run ast-grep rule tests for `checks_root`, raising LintError on engine errors."""
    sgconfig = checks_root.sgconfig
    if sgconfig is None or not has_configured_test_cases(sgconfig):
        return StepResult(ok=True, skipped="no local rule tests found")
    with open_checks_sgconfig(checks_root.sgconfig_path, sgconfig) as sgconfig_path:
        try:
            result = run_rule_tests(sgconfig=sgconfig_path, root=root)
        except ToolNotFoundError as error:
            raise LintError(str(error)) from error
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
