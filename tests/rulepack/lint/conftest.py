import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.engine.outcome import Finding
from rulepack.lint.models import StepResult
from tests.rulepack.helpers import init_git_repository, run_git


@pytest.fixture
def feature_repository(tmp_path: Path) -> Path:
    """A real git repo with a.py, b.py and notes.txt on main, checked out on feature."""
    repository = tmp_path / "feature"
    repository.mkdir()
    for name in ("a.py", "b.py", "notes.txt"):
        (repository / name).write_text("x = 1\n", encoding="utf-8")
    init_git_repository(repository)
    run_git(repository, "checkout", "--quiet", "-b", "feature")
    return repository


@pytest.fixture
def sample_error_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_error.py"


@pytest.fixture(params=["untracked", "changed", "staged"])
def path_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


@pytest.fixture(params=[(), ("--changed",)], ids=["full", "changed"])
def scan_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture
def scan_print_target(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[[str], Finding]:
    """Scan a file whose one print() call matches sample-warning, with a JSON flag."""
    (lint_sandbox / "target.py").write_text("print(1)\n", encoding="utf-8")

    def scan(json_flag: str) -> Finding:
        completed = run_rulepack(
            "lint",
            json_flag,
            "--only",
            "scan",
            "--files",
            "target.py",
            working_directory=lint_sandbox,
        )
        assert completed.returncode == 1
        report = TypeAdapter(dict[str, StepResult]).validate_json(completed.stdout)
        [finding] = report["scan"].findings
        assert isinstance(finding, Finding)
        return finding

    return scan


@pytest.fixture
def run_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture
def run_detailed_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--json-details", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture(
    params=[
        (),
        ("--changed", "--base-ref", "main"),
        ("--files", "example.js", "./--help"),
    ],
    ids=["full", "changed", "files"],
)
def scan_mode_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    arguments: tuple[str, ...] = request.param
    return arguments


@pytest.fixture
def _clean_invalid_fixtures(lint_sandbox: Path) -> None:
    for path in (lint_sandbox / "invalid").rglob("*.py"):
        path.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def declare_invalid_fixture(lint_sandbox: Path) -> Callable[[str], None]:
    """Point the sandbox's [fixtures].invalid at one other path."""

    def declare(name: str) -> None:
        config = lint_sandbox / ".rulepack.toml"
        content = config.read_text(encoding="utf-8")
        config.write_text(
            content.replace('invalid = ["invalid"]', f'invalid = ["{name}"]'),
            encoding="utf-8",
        )

    return declare


@pytest.fixture
def _declare_missing_fixture(declare_invalid_fixture: Callable[[str], None]) -> None:
    declare_invalid_fixture("missing")


@pytest.fixture
def _declare_root_fixture(
    lint_sandbox: Path,
    sample_error_file: Path,
    declare_invalid_fixture: Callable[[str], None],
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    declare_invalid_fixture(sample_error_file.name)


@pytest.fixture
def _move_checks_to_custom_folder(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint").rename(lint_sandbox / "checks")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'checks_dir = "checks"\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


@pytest.fixture
def _write_sgconfig_without_tests_to_checks_dir(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )


@pytest.fixture(params=["scan", "fixtures"])
def scanning_step(request: pytest.FixtureRequest) -> str:
    step: str = request.param
    return step


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    """Commit the feature branch's files again, with no history shared with main."""
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture
def _nest_failing_rule_test(lint_sandbox: Path) -> None:
    """Move the rule tests one folder down and make sample-error's test fail."""
    tests = lint_sandbox / "lint" / "rule-tests"
    nested = tests / "nested"
    nested.mkdir()
    for path in tests.glob("*.yml"):
        path.rename(nested / path.name)
    test = nested / "sample-error-test.yml"
    bare_except = "valid:\n  - |\n    try:\n        run()\n    except:\n        pass"
    test.write_text(
        test.read_text(encoding="utf-8").replace("valid:", bare_except, 1),
        encoding="utf-8",
    )


@pytest.fixture
def _remove_rule_tests_leaving_a_subfolder(lint_sandbox: Path) -> None:
    tests = lint_sandbox / "lint" / "rule-tests"
    for path in tests.glob("*.yml"):
        path.unlink()
    (tests / "nested").mkdir()


@pytest.fixture
def sarif_path(lint_sandbox: Path) -> Path:
    return lint_sandbox / "reports" / "lint.sarif"


@pytest.fixture
def run_sarif_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    sarif_path: Path,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run the scan step, writing its SARIF report to sarif_path."""

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "lint",
            "--only",
            "scan",
            "--sarif",
            str(sarif_path),
            *arguments,
            working_directory=lint_sandbox,
        )

    return run


@pytest.fixture(params=["--json", "--json-details"])
def json_flag(request: pytest.FixtureRequest) -> str:
    flag: str = request.param
    return flag


@pytest.fixture(params=["hint", "info", "warning", "error"])
def _write_function_rule(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    """A rule that fires once on valid/greeting.py, at each enabled severity."""
    (lint_sandbox / "lint" / "rules" / "function-definition.yml").write_text(
        f"id: function-definition\nlanguage: Python\nseverity: {request.param}\n"
        "message: Function found\nrule:\n  kind: function_definition\n",
        encoding="utf-8",
    )


@pytest.fixture
def _copy_findings_to_non_ascii_path(
    lint_sandbox: Path, sample_error_file: Path, sample_warning_file: Path
) -> None:
    folder = lint_sandbox / "valid" / "módulo"
    folder.mkdir()
    shutil.copy(sample_error_file, folder / "errör.py")
    shutil.copy(sample_warning_file, folder / "wärning.py")
    (folder / "ünïcode.py").write_text('x = "ñé"; print("ñ")\n', encoding="utf-8")


@pytest.fixture
def non_ascii_finding_locations(
    _copy_findings_to_non_ascii_path: None,  # pylint: disable=unused-argument  # files exist first
) -> list[tuple[str, str, int]]:
    """The rule, path and line of each finding in the non-ASCII files."""
    return [
        ("sample-error", "valid/módulo/errör.py", 4),
        ("sample-warning", "valid/módulo/wärning.py", 2),
        ("sample-warning", "valid/módulo/ünïcode.py", 1),
    ]


@pytest.fixture
def _write_stale_sarif_report(sarif_path: Path) -> None:
    sarif_path.parent.mkdir()
    sarif_path.write_text("stale", encoding="utf-8")


@pytest.fixture
def _stage_warning_then_clean_working_copy(
    lint_sandbox: Path, sample_warning_file: Path
) -> None:
    """Stage a file with a warning, then remove the warning from the working copy."""
    target = lint_sandbox / "valid" / "staged.py"
    shutil.copy(sample_warning_file, target)
    run_git(lint_sandbox, "add", "valid/staged.py")
    target.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture(
    params=[
        '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "x"}}, "results": [',
        '{"version": "2.0.0", "runs": [{"results": []}]}',
        '{"version": "2.1.0", "runs": []}',
        '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "x"}}}]}',
        '{"version": "2.1.0", "runs": [{"results": []}]}',
    ],
    ids=["truncated", "old-version", "no-runs", "no-results", "no-tool"],
)
def incomplete_sarif_document(request: pytest.FixtureRequest) -> str:
    document: str = request.param
    return document


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(request: pytest.FixtureRequest) -> Finding:
    return Finding(
        file="target.py", line=1, rule="sample", severity=request.param, message="m"
    )
