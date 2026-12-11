import subprocess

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
