import contextlib
import tempfile
from collections.abc import Generator
from pathlib import Path

from rulepack.config import ResolvedConfig
from rulepack.engine import RuleTestResult, run_rule_tests
from rulepack.lint import StepResult
from rulepack.sgconfig import ChecksRoot, Sgconfig, list_rule_yaml, load_checks_root


def has_rule_test_files(sgconfig: Sgconfig) -> bool:
    """Whether any configured test directory contains at least one YAML file."""
    return any(
        directory.is_dir() and bool(list_rule_yaml(directory))
        for directory in sgconfig.list_test_directories()
    )


def collect_rule_test_diagnostics(result: RuleTestResult) -> list[str]:
    """Native ast-grep test output, preserving stdout and stderr when present."""
    diagnostics = [
        output.strip() for output in (result.stdout, result.stderr) if output.strip()
    ]
    return diagnostics or ["ast-grep test failed"]


@contextlib.contextmanager
def open_checks_sgconfig(checks_root: ChecksRoot) -> Generator[Path, None, None]:
    """Yield the explicit sgconfig path, or a temporary one for conventional layouts."""
    if checks_root.sgconfig_path is not None:
        yield checks_root.sgconfig_path
        return
    assert checks_root.sgconfig is not None
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        path = Path(directory) / "sgconfig.yml"
        path.write_text(checks_root.sgconfig.dump_yaml(), encoding="utf-8")
        yield path


def execute_checks_rule_tests(*, checks_root: ChecksRoot, root: Path) -> list[str]:
    """Run ast-grep rule tests for `checks_root`, returning diagnostics on failure."""
    if checks_root.sgconfig is None or not has_rule_test_files(checks_root.sgconfig):
        return []
    with open_checks_sgconfig(checks_root) as sgconfig_path:
        result = run_rule_tests(sgconfig=sgconfig_path, root=root)
    if result.ok:
        return []
    return collect_rule_test_diagnostics(result)


def run_local_rule_tests(config: ResolvedConfig) -> StepResult:
    """Run only the project's local rule tests, never falling back to dependencies."""
    checks_root = load_checks_root(checks_dir=config.checks_dir)
    if checks_root.sgconfig is None or not has_rule_test_files(checks_root.sgconfig):
        return StepResult(ok=True, skipped="no local rule tests found")
    with open_checks_sgconfig(checks_root) as sgconfig_path:
        result = run_rule_tests(sgconfig=sgconfig_path, root=config.root)
    if result.ok:
        return StepResult(ok=True)
    return StepResult(ok=False, messages=collect_rule_test_diagnostics(result))
