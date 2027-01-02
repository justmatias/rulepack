import subprocess
from collections.abc import Callable

from rulepack.adapters.engine import (
    INVALID_STREAM_MESSAGE,
    parse_stream_finding,
)
from rulepack.core.models.lint import EngineError, FileListTarget, Finding
from rulepack.core.ports import PreparedScanner


def test_json_stream_names_the_field_when_a_match_is_invalid(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    invalid_stream_match: tuple[subprocess.CompletedProcess[str], str],
    scanner: PreparedScanner,
    single_file_target: FileListTarget,
) -> None:
    completed, reason = invalid_stream_match
    patch_batched_run(completed)

    result = scanner.scan_json(single_file_target)

    assert result == EngineError(messages=[f"{INVALID_STREAM_MESSAGE}: {reason}"])


def test_stream_finding_lowercases_the_severity_when_ast_grep_prints_it_uppercase(
    stream_match_json: Callable[[str], str],
) -> None:
    line = stream_match_json("no-print").replace('"error"', '"WARNING"')

    assert parse_stream_finding(line) == Finding(
        file="a.py",
        line=1,
        rule="no-print",
        severity="warning",
        message="msg",
        column=1,
        end_line=1,
        end_column=2,
    )


def test_stream_finding_accepts_an_empty_message_when_the_match_message_is_blank(
    stream_match_json: Callable[[str], str],
) -> None:
    line = stream_match_json("no-print").replace('"msg"', '""')

    assert parse_stream_finding(line) == Finding(
        file="a.py",
        line=1,
        rule="no-print",
        severity="error",
        message="",
        column=1,
        end_line=1,
        end_column=2,
    )
