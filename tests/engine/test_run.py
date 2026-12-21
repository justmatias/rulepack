import json
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.engine import (
    EngineError,
    find_tool,
    parse_file_inspection,
    parse_inspection,
)
from rulepack.engine.run import (  # pylint: disable=import-private-name  # batching helpers under test
    _file_batches,
    _merge_batches,
    _merge_sarif,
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


def test_file_batches_yield_nothing_when_there_are_no_files() -> None:
    assert not list(_file_batches([]))


def test_file_batches_split_files_when_the_selection_exceeds_the_budget() -> None:
    files = ["a" * 10_000, "b" * 10_000, "c" * 10_000]

    batches = list(_file_batches(files))

    assert batches == [files[:2], files[2:]]


def test_merge_sarif_appends_results_when_documents_carry_runs() -> None:
    first = json.dumps({
        "version": "2.1.0",
        "runs": [{"results": [{"ruleId": "a"}]}],
    })
    second = json.dumps({
        "version": "2.1.0",
        "runs": [{"results": [{"ruleId": "b"}]}],
    })

    merged = json.loads(_merge_sarif([first, second]))

    assert merged["version"] == "2.1.0"
    assert merged["runs"][0]["results"] == [{"ruleId": "a"}, {"ruleId": "b"}]


def test_merge_sarif_writes_nothing_when_no_document_parses() -> None:
    assert _merge_sarif(["", "  "]) == ""


def test_merge_batches_discards_output_when_a_batch_is_an_engine_error() -> None:
    completed = [
        subprocess.CompletedProcess(["ast-grep"], 0, '{"ruleId": "a"}\n', ""),
        subprocess.CompletedProcess(["ast-grep"], 2, "", "broken rule\n"),
    ]

    merged = _merge_batches(command=["ast-grep"], completed=completed, sarif=False)

    assert merged.returncode == 2
    assert merged.stdout == ""
    assert merged.stderr == "broken rule\n"


def test_merge_batches_discards_output_when_a_batch_finds_nothing_at_exit_one() -> None:
    completed = [
        subprocess.CompletedProcess(["ast-grep"], 1, "", ""),
        subprocess.CompletedProcess(["ast-grep"], 1, '{"ruleId": "b"}\n', ""),
    ]

    merged = _merge_batches(command=["ast-grep"], completed=completed, sarif=False)

    assert merged.returncode == 1
    assert merged.stdout == ""


def test_merge_batches_joins_output_when_every_batch_is_acceptable() -> None:
    completed = [
        subprocess.CompletedProcess(["ast-grep"], 0, '{"ruleId": "a"}\n', ""),
        subprocess.CompletedProcess(["ast-grep"], 1, '{"ruleId": "b"}\n', ""),
    ]

    merged = _merge_batches(command=["ast-grep"], completed=completed, sarif=False)

    assert merged.returncode == 1
    assert merged.stdout == '{"ruleId": "a"}\n{"ruleId": "b"}\n'


def test_merge_batches_merges_documents_when_the_scan_writes_sarif() -> None:
    completed = [
        subprocess.CompletedProcess(
            ["ast-grep"],
            0,
            '{"version": "2.1.0", "runs": [{"results": [{"ruleId": "a"}]}]}',
            "",
        ),
        subprocess.CompletedProcess(
            ["ast-grep"],
            1,
            '{"version": "2.1.0", "runs": [{"results": [{"ruleId": "b"}]}]}',
            "",
        ),
    ]

    merged = _merge_batches(command=["ast-grep"], completed=completed, sarif=True)

    assert json.loads(merged.stdout)["runs"][0]["results"] == [
        {"ruleId": "a"},
        {"ruleId": "b"},
    ]
