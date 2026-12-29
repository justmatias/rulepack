import subprocess
from collections.abc import Callable
from pathlib import Path

from rulepack.engine import AstGrepScan, EngineError, Finding
from rulepack.engine.findings import INVALID_STREAM_MESSAGE, parse_stream_finding


def test_json_stream_names_the_field_when_a_match_is_invalid(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    invalid_stream_match: tuple[subprocess.CompletedProcess[str], str],
    tmp_path: Path,
) -> None:
    completed, reason = invalid_stream_match
    patch_batched_run(completed)

    result = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=["a.py"]
    ).run_json()

    assert result.outcome == EngineError(
        messages=[f"{INVALID_STREAM_MESSAGE}: {reason}"]
    )


def test_stream_finding_lowercases_severity_when_the_message_is_empty(
    stream_match_json: Callable[[str], str],
) -> None:
    line = (
        stream_match_json("no-print")
        .replace('"error"', '"WARNING"')
        .replace('"msg"', '""')
    )

    assert parse_stream_finding(line) == Finding(
        file="a.py",
        line=1,
        rule="no-print",
        severity="warning",
        message="",
        column=1,
        end_line=1,
        end_column=2,
    )
