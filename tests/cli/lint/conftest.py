import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from pydantic import TypeAdapter

from rulepack.engine import INVALID_STREAM_MESSAGE, Finding
from rulepack.lint import StepResult
from tests import run_git


@pytest.fixture
def _set_ascii_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")


@pytest.fixture(
    params=[
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("--changed", "--staged"), True, ["local.py"]),
        (("--files", "../b/other.py"), True, [str(Path("../b/other.py"))]),
        (("--changed",), False, []),
        (("--changed", "--staged"), False, []),
    ],
    ids=[
        "full",
        "changed",
        "staged",
        "explicit-sibling",
        "changed-sibling-only",
        "staged-sibling-only",
    ],
)
def nested_scan_case(
    request: pytest.FixtureRequest,
) -> tuple[tuple[str, ...], bool, list[str]]:
    return request.param


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


@pytest.fixture(
    params=[(), ("--staged",), ("--base-ref", "HEAD~1")],
    ids=["changed", "staged", "committed"],
)
def scan_type_change(
    *,
    request: pytest.FixtureRequest,
    lint_sandbox: Path,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    commit: Callable[..., None],
) -> Callable[[], tuple[int, dict[str, Any]]]:
    def scan() -> tuple[int, dict[str, Any]]:
        if "--base-ref" in request.param:
            commit(lint_sandbox)
        else:
            run_git(lint_sandbox, "add", "--all")
        return run_lint("--changed", *request.param)

    return scan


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
            "--files",
            "target.py",
            working_directory=lint_sandbox,
        )
        assert completed.returncode == 1
        report = TypeAdapter(dict[str, StepResult]).validate_json(completed.stdout)
        [finding] = report["scan"].findings
        return finding

    return scan


@pytest.fixture
def run_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict[str, Any]]]:
    def run(*arguments: str) -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture(
    params=[
        (
            2,
            '{"range":{"start":{"line":0,"column":0},"end":{"line":0,"column":1}}}\n',
            "ast-grep: scan interrupted",
        ),
        (
            0,
            "{\n",
            (
                f"{INVALID_STREAM_MESSAGE}: Invalid JSON: "
                "EOF while parsing an object at line 1 column 1"
            ),
        ),
        (0, "{}\n", f"{INVALID_STREAM_MESSAGE}: range: Field required"),
        (1, "", "ast-grep scan exited with code 1"),
    ],
    ids=[
        "operational-failure-after-finding",
        "invalid-json",
        "invalid-finding",
        "missing-finding",
    ],
)
def failed_json_scan_diagnostic(
    request: pytest.FixtureRequest,
) -> tuple[subprocess.CompletedProcess[str], str]:
    returncode, stdout, diagnostic = request.param
    stderr = diagnostic + "\n" if returncode == 2 else ""
    completed = subprocess.CompletedProcess(["ast-grep"], returncode, stdout, stderr)
    return completed, diagnostic


@pytest.fixture
def _stub_failed_json_scan(
    *,
    failed_json_scan_diagnostic: tuple[subprocess.CompletedProcess[str], str],
    monkeypatch: pytest.MonkeyPatch,
    lint_sandbox: Path,
) -> None:
    completed, _ = failed_json_scan_diagnostic
    monkeypatch.chdir(lint_sandbox)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed)


@pytest.fixture
def run_detailed_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict[str, Any]]]:
    def run(*arguments: str) -> tuple[int, dict[str, Any]]:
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
def _declare_root_fixture(
    *,
    lint_sandbox: Path,
    sample_error_file: Path,
    declare_invalid_fixture: Callable[[str], None],
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    declare_invalid_fixture(sample_error_file.name)


@pytest.fixture(
    params=[
        "ruleDirs: rules",
        "testConfigs: [{}]",
        "testConfigs: [{test_dir: rule-tests}]",
        "testConfigs: [rule-tests]",
        "customLanguages: {mojo: {}}",
        "customLanguages: {mojo: parser.so}",
    ],
    ids=[
        "rule-dirs-not-a-list",
        "test-dir-missing",
        "test-dir-field-name",
        "test-config-not-a-mapping",
        "library-path-missing",
        "language-not-a-mapping",
    ],
)
def _write_malformed_checks_dir_sgconfig(
    request: pytest.FixtureRequest, lint_sandbox: Path
) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        f"{request.param}\n", encoding="utf-8"
    )


@pytest.fixture(
    params=[("test", "--only", "rules"), ("lint",), ("test", "--only", "fixtures")],
    ids=["rules", "scan", "fixtures"],
)
def ast_grep_command(request: pytest.FixtureRequest) -> tuple[str, ...]:
    """A rulepack command that runs ast-grep with the merged sgconfig."""
    command: tuple[str, ...] = request.param
    return command


@pytest.fixture
def sarif_path(lint_sandbox: Path) -> Path:
    return lint_sandbox / "reports" / "lint.sarif"


@pytest.fixture
def run_sarif_lint(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    sarif_path: Path,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run the scan step, writing its SARIF report to sarif_path."""

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "lint",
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
    *, lint_sandbox: Path, sample_error_file: Path, sample_warning_file: Path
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
    """A report from an earlier run, with one result for the rule `stale`."""
    sarif_path.parent.mkdir()
    sarif_path.write_text(
        '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
        '"results": [{"ruleId": "stale"}]}]}\n',
        encoding="utf-8",
    )


@pytest.fixture(
    params=[
        (("--files", "valid/greeting.py"), "valid/../valid/greeting.py"),
        ((), ".rulepack.toml"),
        ((), "lint/rules/sample-error.yml"),
        ((), "valid/greeting.py"),
    ],
    ids=["selected-file", "project-config", "rule-file", "scanned-file"],
)
def existing_input_destination(
    request: pytest.FixtureRequest,
) -> tuple[tuple[str, ...], str]:
    """Lint arguments and a SARIF destination that names an existing input."""
    case: tuple[tuple[str, ...], str] = request.param
    return case


@pytest.fixture(
    params=["rulepack.lock", "lint/rules/report.sarif"],
    ids=["lock-file", "rule-folder"],
)
def missing_input_destination(request: pytest.FixtureRequest) -> str:
    """A SARIF destination where lint would later read a lock file or a rule."""
    destination: str = request.param
    return destination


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
        ("--changed", "--staged", "--base-ref", "missing-ref"),
        ("--changed", "--base-ref", "missing-ref", "--staged"),
    ],
    ids=["staged-first", "base-ref-first"],
)
def staged_and_base_ref_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    arguments: tuple[str, ...] = request.param
    return arguments


@pytest.fixture
def _configure_missing_default_base_ref(lint_sandbox: Path) -> None:
    (lint_sandbox / ".rulepack.toml").write_text(
        '[changed]\nbase_ref = "missing-ref"\n', encoding="utf-8"
    )


@pytest.fixture
def _stage_two_warning_files(lint_sandbox: Path, sample_warning_file: Path) -> None:
    for name in ("first.py", "second.py"):
        shutil.copy(sample_warning_file, lint_sandbox / "valid" / name)
    run_git(lint_sandbox, "add", "valid")


@pytest.fixture
def subprocess_run_spy() -> Mock:
    return Mock(wraps=subprocess.run)


@pytest.fixture
def _spy_on_subprocess_run(
    subprocess_run_spy: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "run", subprocess_run_spy)
