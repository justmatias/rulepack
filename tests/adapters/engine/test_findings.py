import subprocess
from collections.abc import Callable

from rulepack.adapters.engine.ast_grep.findings import (
    INVALID_STREAM_MESSAGE,
    parse_stream_finding,
)
from rulepack.adapters.engine.ast_grep.scan import AstGrepScan
from rulepack.core.models.lint import EngineError, Finding


def test_json_stream_names_the_field_when_a_match_is_invalid(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    invalid_stream_match: tuple[subprocess.CompletedProcess[str], str],
    single_file_scan: AstGrepScan,
) -> None:
    completed, reason = invalid_stream_match
    patch_batched_run(completed)

    result = single_file_scan.run_json()

    assert result == EngineError(messages=[f"{INVALID_STREAM_MESSAGE}: {reason}"])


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
