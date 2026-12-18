import json
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from rulepack.engine import EngineError, find_tool, parse_inspection
from rulepack.engine.run import (  # pylint: disable=import-private-name  # batching helpers under test
    _file_batches,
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


def test_parse_inspection_returns_engine_error_when_summary_is_unrecognized() -> None:
    completed = subprocess.CompletedProcess(
        args=["ast-grep"],
        returncode=0,
        stdout="",
        stderr="sg: entity|rule|no-print: finalSeverity=Warning\n",
    )

    outcome = parse_inspection(completed)
    assert isinstance(outcome, EngineError)
    assert "unrecognized ast-grep --inspect output" in outcome.messages[0]


def test_file_batches_yields_nothing_when_there_are_no_files() -> None:
    batches = _file_batches(
        executable="ast-grep", sgconfig=Path("sgconfig.yml"), files=[]
    )

    assert not list(batches)


def test_merge_sarif_returns_empty_when_there_are_no_documents() -> None:
    assert _merge_sarif([]) == ""


def test_merge_sarif_returns_the_first_document_when_none_carry_json() -> None:
    assert _merge_sarif(["", "  "]) == ""


def test_merge_sarif_merges_every_run_when_documents_have_results() -> None:
    first = json.dumps({"version": "2.1.0", "runs": [{"results": [{"ruleId": "a"}]}]})
    second = json.dumps({
        "version": "2.1.0",
        "runs": [{"results": [{"ruleId": "b"}]}, {}],
    })

    merged = json.loads(_merge_sarif([first, second]))

    assert merged["version"] == "2.1.0"
    assert merged["runs"][0]["results"] == [{"ruleId": "a"}, {"ruleId": "b"}]
