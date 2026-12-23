import shutil
import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from rulepack.engine.findings import INVALID_STREAM_MESSAGE
from tests.helpers import INVERTED_SAMPLE_ERROR_TEST, run_git


@pytest.fixture
def _set_ascii_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")


@pytest.fixture(
    params=[
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("../b/other.py",), True, [str(Path("../b/other.py"))]),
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
    scan: Callable[..., tuple[int, dict[str, Any]]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict[str, Any]]]:
    return partial(scan, lint_sandbox)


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
        ("example.js", "./--help"),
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


@pytest.fixture
def launched_commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Every command launched through `subprocess.run`, which still runs."""
    commands: list[list[str]] = []
    real_run = subprocess.run

    def record(command: list[str], **options: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return real_run(command, **options)  # pylint: disable=subprocess-run-check

    monkeypatch.setattr(subprocess, "run", record)
    return commands


@pytest.fixture(params=["main", ""])
def unused_base_ref(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=["consumer", "source"])
def sgconfig_without_test_directory(
    *, request: pytest.FixtureRequest, path_consumer: Path, source_work: Path
) -> Path:
    """The consumer's or the pack source's sgconfig path."""
    root = path_consumer if request.param == "consumer" else source_work
    return root / "lint" / "sgconfig.yml"


@pytest.fixture
def _write_sgconfig_without_test_directory(
    sgconfig_without_test_directory: Path,
) -> None:
    sgconfig_without_test_directory.parent.mkdir(exist_ok=True)
    sgconfig_without_test_directory.write_text(
        "ruleDirs: []\ntestConfigs: [{}]\n", encoding="utf-8"
    )


@pytest.fixture(
    params=["id: [unclosed\n", INVERTED_SAMPLE_ERROR_TEST],
    ids=["malformed", "failing"],
)
def _break_pack_rule_tests(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(request.param, encoding="utf-8")


@pytest.fixture(params=[("on", "on"), ('"0123"', "0123"), ('"false"', "false")])
def scalar_check_id(request: pytest.FixtureRequest, source_work: Path) -> str:
    yaml_id, check_id = request.param
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(
        check.read_text(encoding="utf-8").replace("id: sample-error", f"id: {yaml_id}"),
        encoding="utf-8",
    )
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("sample-error", check_id),
        encoding="utf-8",
    )
    return check_id
