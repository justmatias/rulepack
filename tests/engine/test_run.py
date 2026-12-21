import json
import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import (
    INVALID_SARIF_MESSAGE,
    EngineError,
    find_tool,
    parse_file_inspection,
    parse_inspection,
    run_json_scan,
    run_sarif_scan,
)


def test_find_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(find_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


@pytest.mark.usefixtures("_patch_tool_directories")
def test_find_tool_returns_the_tool_on_path_when_none_is_bundled(
    tool_directory: Path,
) -> None:
    tool = tool_directory / "ast-grep.exe"
    tool.touch(mode=0o755)

    assert Path(find_tool("ast-grep.exe")) == tool


def test_parse_inspection_returns_severities_by_rule_id_when_stderr_lists_entity_rules() -> (
    None
):
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr=(
            "sg: entity|rule|no-print: finalSeverity=Warning\n"
            "sg: entity|rule|no-eval: finalSeverity=Error\n"
            "sg: summary|rule: effectiveRuleCount=2\n"
        ),
    )

    assert parse_inspection(completed) == {"no-print": "warning", "no-eval": "error"}


def test_parse_inspection_returns_engine_error_when_exit_is_nonzero() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=1,
        stdout="",
        stderr="bad sgconfig\n",
    )

    assert parse_inspection(completed) == EngineError(messages=["bad sgconfig"])


def test_parse_file_inspection_returns_files_with_rules_when_stderr_lists_entity_files() -> (
    None
):
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=1,
        stdout="",
        stderr=(
            "sg: entity|rule|no-print: finalSeverity=Error\n"
            "sg: entity|file|app.py: language=Python,appliedRuleCount=2\n"
            "sg: entity|file|notes.md: language=Markdown,appliedRuleCount=0\n"
            "sg: entity|file|page.html: language=Html,appliedRuleCount=0\n"
            "sg: entity|file|page.html: language=JavaScript,appliedRuleCount=1\n"
            "sg: summary|file: scannedFileCount=3,skippedFileCount=0\n"
        ),
    )

    assert parse_file_inspection(completed) == {Path("app.py"), Path("page.html")}


def test_parse_file_inspection_returns_engine_error_when_file_summary_is_missing() -> (
    None
):
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=6,
        stdout="",
        stderr="Error: Cannot read configuration.\n",
    )

    assert parse_file_inspection(completed) == EngineError(
        messages=["Error: Cannot read configuration."]
    )


def test_parse_file_inspection_reads_file_lines_when_ast_grep_adds_a_field() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr=(
            "sg: entity|file|app.py: language=Python,appliedRuleCount=1,parseTime=3ms\n"
            "sg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
        ),
    )

    assert parse_file_inspection(completed) == {Path("app.py")}


def test_parse_file_inspection_returns_engine_error_when_rule_count_is_missing() -> (
    None
):
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr=(
            "sg: entity|file|app.py: language=Python,ruleCount=1\n"
            "sg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
        ),
    )

    assert parse_file_inspection(completed) == EngineError(
        messages=["ast-grep --inspect file line lacks 'appliedRuleCount'"]
    )


def test_parse_inspection_returns_engine_error_when_final_severity_is_missing() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr="sg: entity|rule|no-print: severity=Warning\n",
    )

    assert parse_inspection(completed) == EngineError(
        messages=["ast-grep --inspect rule line lacks 'finalSeverity'"]
    )


def test_inspection_returns_engine_error_when_trace_is_incomplete(
    incomplete_trace: str,
) -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout='{"file":"app.py"}',
        stderr=f"{incomplete_trace}\nsg: summary|file: scannedFileCount=1,skippedFileCount=0\n",
    )

    assert isinstance(parse_file_inspection(completed), EngineError)


_STREAM_MATCH = (
    '{{"file": "a.py", "ruleId": "{rule}", "severity": "error", '
    '"message": "msg", "range": {{"start": {{"line": 0, "column": 0}}, '
    '"end": {{"line": 0, "column": 1}}}}}}\n'
)
_SARIF_LOG = (
    '{{"version": "2.1.0", "runs": [{{"tool": {{"driver": {{"name": "ast-grep"}}}}, '
    '"results": [{{"ruleId": "{rule}", "level": "error", "message": {{"text": "msg"}}, '
    '"locations": [{{"physicalLocation": {{"artifactLocation": {{"uri": "a.py"}}, '
    '"region": {{"startLine": 1}}}}}}]}}]}}]}}'
)
_LONG_FILES = ["a" * 10_000, "b" * 10_000, "c" * 10_000]


def test_run_json_scan_merges_findings_when_selection_exceeds_argv_budget(
    patch_batched_run: Callable[
        [list[subprocess.CompletedProcess[str]]], list[list[str]]
    ],
    tmp_path: Path,
) -> None:
    batches = patch_batched_run([
        subprocess.CompletedProcess(
            ["ast-grep"], 0, _STREAM_MATCH.format(rule="a"), ""
        ),
        subprocess.CompletedProcess(
            ["ast-grep"], 1, _STREAM_MATCH.format(rule="b"), ""
        ),
    ])

    outcome = run_json_scan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=_LONG_FILES
    )

    assert batches == [_LONG_FILES[:2], _LONG_FILES[2:]]
    assert not isinstance(outcome, EngineError)
    assert [finding.rule for finding in outcome] == ["a", "b"]


def test_run_json_scan_returns_engine_error_when_a_batch_fails(
    patch_batched_run: Callable[
        [list[subprocess.CompletedProcess[str]]], list[list[str]]
    ],
    tmp_path: Path,
) -> None:
    patch_batched_run([
        subprocess.CompletedProcess(
            ["ast-grep"], 0, _STREAM_MATCH.format(rule="a"), ""
        ),
        subprocess.CompletedProcess(["ast-grep"], 2, "", "broken rule\n"),
    ])

    outcome = run_json_scan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=_LONG_FILES
    )

    assert outcome == EngineError(messages=["broken rule"])


def test_run_sarif_scan_merges_results_when_selection_exceeds_argv_budget(
    patch_batched_run: Callable[
        [list[subprocess.CompletedProcess[str]]], list[list[str]]
    ],
    tmp_path: Path,
) -> None:
    patch_batched_run([
        subprocess.CompletedProcess(["ast-grep"], 0, _SARIF_LOG.format(rule="a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 1, _SARIF_LOG.format(rule="b"), ""),
    ])

    result = run_sarif_scan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=_LONG_FILES
    )

    assert not isinstance(result.outcome, EngineError)
    assert [finding.rule for finding in result.outcome] == ["a", "b"]
    merged = json.loads(result.document)
    assert [item["ruleId"] for item in merged["runs"][0]["results"]] == ["a", "b"]


def test_run_sarif_scan_returns_engine_error_when_batches_emit_no_sarif(
    patch_batched_run: Callable[
        [list[subprocess.CompletedProcess[str]]], list[list[str]]
    ],
    tmp_path: Path,
) -> None:
    patch_batched_run([
        subprocess.CompletedProcess(["ast-grep"], 0, "", ""),
        subprocess.CompletedProcess(["ast-grep"], 0, "  ", ""),
    ])

    result = run_sarif_scan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=_LONG_FILES
    )

    assert result.outcome == EngineError(messages=[INVALID_SARIF_MESSAGE])
