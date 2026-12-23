import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import (
    AstGrepScan,
    EngineError,
    find_tool,
    parse_file_inspection,
    parse_inspection,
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


def test_run_json_scan_merges_findings_when_selection_exceeds_argv_budget(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    long_file_selection: list[str],
    stream_match_json: Callable[[str], str],
    tmp_path: Path,
) -> None:
    batches = patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("b"), ""),
    )

    outcome = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=long_file_selection
    ).run_json()

    assert batches == [long_file_selection[:2], long_file_selection[2:]]
    assert not isinstance(outcome, EngineError)
    assert [finding.rule for finding in outcome] == ["a", "b"]


def test_run_json_scan_returns_engine_error_when_a_batch_fails(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    long_file_selection: list[str],
    stream_match_json: Callable[[str], str],
    tmp_path: Path,
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 2, "", "broken rule\n"),
    )

    outcome = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=long_file_selection
    ).run_json()

    assert outcome == EngineError(messages=["broken rule"])


def test_run_json_inspected_returns_engine_error_when_a_batch_crashes_before_listing_files(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    long_file_selection: list[str],
    tmp_path: Path,
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(
            ["ast-grep"],
            0,
            "",
            "sg: summary|file: scannedFileCount=0,skippedFileCount=2\n",
        ),
        subprocess.CompletedProcess(["ast-grep"], 101, "", "thread main panicked\n"),
    )

    outcome = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=long_file_selection
    ).run_json_inspected()

    assert outcome.outcome == EngineError(messages=["thread main panicked"])


def test_run_json_inspected_lists_the_applicable_files_when_ast_grep_traces_them(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    tmp_path: Path,
    inspection_trace_case: tuple[str, set[Path] | None],
) -> None:
    trace, files = inspection_trace_case
    patch_batched_run(subprocess.CompletedProcess(["ast-grep"], 0, "", trace))

    result = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=["a.py", "b.js"]
    ).run_json_inspected()

    assert result.outcome == []
    assert result.files == files


def test_run_text_lists_only_the_files_a_rule_applies_to_when_ast_grep_traces_them(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        files=[path.name for path in inspection_files],
    ).run_text()

    assert result.files == {Path("app.js"), Path("page.html"), Path("rule.mdc")}
    assert "no-debugger" in result.stdout
    assert "sg: " not in result.stderr


def test_run_text_cannot_say_which_files_apply_when_the_sgconfig_cannot_load(
    *, inspection_root: Path
) -> None:
    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "missing.yml",
        files=["app.js"],
    ).run_text()

    assert not result.ok
    assert result.files is None


def test_run_text_lists_a_file_when_its_name_starts_with_a_dash(
    inspection_root: Path,
) -> None:
    (inspection_root / "-dashed.js").write_text("debugger\n", encoding="utf-8")

    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        files=["-dashed.js", "notes.md"],
    ).run_text()

    assert result.files == {Path("-dashed.js")}
