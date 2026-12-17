import os
import subprocess
import sys
from pathlib import Path

import pytest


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


@pytest.fixture(
    params=[
        (0, '{"message":{"text":"match"},"locations":[null]}'),
        (2, '{"message":{"text":"match"},"locations":[null]}'),
        (1, "{}"),
        (1, '{"message":{"text":"match"},"locations":[{"physicalLocation":{}}]}'),
        (1, '{"message":{"text":"match"},"locations":[]}'),
    ],
    ids=[
        "successful-exit",
        "operational-exit",
        "missing-message",
        "missing-region",
        "missing-location",
    ],
)
def scan_with_malformed_sarif_result(
    request: pytest.FixtureRequest,
) -> subprocess.CompletedProcess[str]:
    returncode, result = request.param
    report = (
        '{"version":"2.1.0","runs":[{"tool":{"driver":{"name":"ast-grep"}},'
        f'"results":[{result}]}}]}}'
    )
    return subprocess.CompletedProcess(
        ["ast-grep"], returncode, report, "ast-grep: scan interrupted\n"
    )


@pytest.fixture(
    params=[
        ('{"ruleId":"no-print"}', "range"),
        ('{"range":{"start":{"line":0,"column":0}}}', "range.end"),
        (
            '{"range":{"start":{"line":0,"column":0},"end":{"line":0}}}',
            "range.end.column",
        ),
    ],
    ids=["range", "end", "end-column"],
)
def stream_match_missing_a_field(
    request: pytest.FixtureRequest,
) -> tuple[subprocess.CompletedProcess[str], str]:
    """A scan whose one stream match lacks a field, and that field's path."""
    line, missing_field = request.param
    completed = subprocess.CompletedProcess(["ast-grep"], 0, line + "\n", "")
    return completed, missing_field


@pytest.fixture
def _limit_path_to_system32(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave PATH without the interpreter prefix, where VCRUNTIME140.dll is not."""
    monkeypatch.setenv("PATH", str(Path(os.environ["SYSTEMROOT"]) / "System32"))


@pytest.fixture(
    params=[
        ("posix", "existing", None),
        ("nt", "existing", f"{sys.base_prefix}{os.pathsep}existing"),
        ("nt", "", sys.base_prefix),
    ],
    ids=["posix", "windows", "windows-without-path"],
)
def tool_environment_case(
    request: pytest.FixtureRequest,
) -> tuple[str, str, str | None]:
    case: tuple[str, str, str | None] = request.param
    return case


@pytest.fixture
def _patch_tool_environment(
    tool_environment_case: tuple[str, str, str | None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform_name, path, _ = tool_environment_case
    monkeypatch.setattr(os, "name", platform_name)
    monkeypatch.setenv("PATH", path)


@pytest.fixture
def expected_tool_path(
    tool_environment_case: tuple[str, str, str | None],
    _patch_tool_environment: None,
) -> str | None:
    _, _, expected = tool_environment_case
    return expected
