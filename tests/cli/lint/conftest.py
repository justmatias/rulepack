import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from rulepack.engine import INVALID_STREAM_MESSAGE
from tests.helpers import run_git


@pytest.fixture
def _set_ascii_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")


@pytest.fixture(
    params=[
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("--files", "../b/other.py"), True, [str(Path("../b/other.py"))]),
        (("--changed",), False, []),
    ],
    ids=[
        "full",
        "changed",
        "explicit-sibling",
        "changed-sibling-only",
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
    params=[(), ("--base-ref", "HEAD~1")],
    ids=["changed", "committed"],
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
def _exclude_root_file(
    *,
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    (lint_sandbox / ".rulepack.toml").write_text(
        f'scan.exclude = ["/{sample_error_file.name}"]\n', encoding="utf-8"
    )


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
    params=[
        ([], []),
        (["--changed"], ["--changed"]),
        (["--files", "a.py"], ["--files", "a.py"]),
        (
            ["--files", "a.py", "b.py", "c.py"],
            ["--files", "a.py", "--files", "b.py", "--files", "c.py"],
        ),
        (
            ["--json", "--files", "example.js", "./--help"],
            ["--json", "--files", "example.js", "--files", "./--help"],
        ),
        (
            ["--files", "first one.py", "sub/second one.py"],
            ["--files", "first one.py", "--files", "sub/second one.py"],
        ),
        (
            ["--files", "a.py", "--files", "b.py"],
            ["--files", "a.py", "--files", "b.py"],
        ),
        (
            ["--files", "a.py", "--json", "b.py"],
            ["--files", "a.py", "--json", "b.py"],
        ),
        (["--files", "a.py", "--", "-"], ["--files", "a.py", "--", "-"]),
        (["--files=a.py", "b.py"], ["--files=a.py", "--files", "b.py"]),
        (["--files=--help"], ["--files=--help"]),
    ],
    ids=[
        "empty",
        "no-files-option",
        "one-path",
        "pre-commit-form",
        "help-lookalike-path",
        "paths-with-spaces",
        "repeated-option",
        "option-ends-the-list",
        "double-dash-ends-the-list",
        "attached-path-keeps-list-going",
        "attached-path-lookalike",
    ],
)
def expansion_case(request: pytest.FixtureRequest) -> tuple[list[str], list[str]]:
    """`--files` arguments and their repeated-option expansion."""
    return request.param


@pytest.fixture(
    params=[
        ["--files"],
        ["--json", "--files"],
        ["--files", "--json"],
        ["--files", "--"],
        ["--changed", "--files"],
    ],
    ids=[
        "files-at-the-end",
        "files-at-the-end-after-an-option",
        "option-where-a-path-belongs",
        "double-dash-where-a-path-belongs",
        "changed-before-files",
    ],
)
def pathless_files_arguments(request: pytest.FixtureRequest) -> list[str]:
    """`--files` arguments that select no path."""
    return request.param


@pytest.fixture(
    params=[
        (("--files",), "--files needs at least one FILE"),
        (("--files", "--json"), "--files needs at least one FILE"),
        (("--changed", "--files"), "--files needs at least one FILE"),
        (
            ("--changed", "--files", "a.py"),
            "--changed can't be combined with --files",
        ),
    ],
    ids=[
        "files-at-the-end",
        "option-where-a-path-belongs",
        "changed-before-files",
        "changed-with-a-path",
    ],
)
def files_usage_error(request: pytest.FixtureRequest) -> tuple[tuple[str, ...], str]:
    """Lint arguments that fail usage, and the detail their error names."""
    return request.param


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
