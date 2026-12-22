import subprocess
from collections.abc import Callable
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
        (
            1,
            (
                '{"message":null,"locations":[{"physicalLocation":'
                '{"region":{"startLine":1}}}]}'
            ),
        ),
        (1, '{"message":{"text":"match"},"locations":[{"physicalLocation":{}}]}'),
        (
            1,
            '{"message":{"text":"match"},"locations":[{"physicalLocation":null}]}',
        ),
        (
            1,
            (
                '{"message":{"text":"match"},"locations":[{"physicalLocation":'
                '{"artifactLocation":null,"region":{"startLine":1}}}]}'
            ),
        ),
        (1, '{"message":{"text":"match"},"locations":[]}'),
    ],
    ids=[
        "successful-exit",
        "operational-exit",
        "missing-message",
        "null-message",
        "missing-region",
        "null-physical-location",
        "null-artifact-location",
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


@pytest.fixture(
    params=[
        "sg: malformed",
        "sg: entity|file|app.py: appliedRuleCount=unknown",
        "",
    ]
)
def incomplete_trace(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def long_file_selection() -> list[str]:
    return ["a" * 10_000, "b" * 10_000, "c" * 10_000]


@pytest.fixture
def stream_match_json() -> Callable[[str], str]:
    def build(rule: str) -> str:
        return (
            f'{{"file": "a.py", "ruleId": "{rule}", "severity": "error", '
            '"message": "msg", "range": {"start": {"line": 0, "column": 0}, '
            '"end": {"line": 0, "column": 1}}}\n'
        )

    return build


@pytest.fixture
def sarif_log_json() -> Callable[[str], str]:
    def build(rule: str) -> str:
        return (
            '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
            f'"results": [{{"ruleId": "{rule}", "level": "error", "message": {{"text": "msg"}}, '
            '"locations": [{"physicalLocation": {"artifactLocation": {"uri": "a.py"}, '
            '"region": {"startLine": 1}}}]}]}]}'
        )

    return build


@pytest.fixture
def patch_batched_run(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., list[list[str]]]:
    def patch(
        *responses: subprocess.CompletedProcess[str],
    ) -> list[list[str]]:
        seen_batches: list[list[str]] = []
        iterator = iter(responses)

        def fake_run_tool(
            *, command: list[str], root: Path
        ) -> subprocess.CompletedProcess[str]:
            del root
            seen_batches.append(command[command.index("--") + 1 :])
            return next(iterator)

        monkeypatch.setattr("rulepack.engine.scan.run_tool", fake_run_tool)
        return seen_batches

    return patch
