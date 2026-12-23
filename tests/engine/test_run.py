import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import (
    AstGrepScan,
    EngineError,
    locate_tool,
    run_inspection,
)


def test_locate_tool_returns_bundled_ast_grep_when_it_is_installed() -> None:
    resolved = Path(locate_tool("ast-grep")).parent

    assert resolved in {
        Path(sysconfig.get_path("scripts")),
        Path(sys.executable).parent,
    }


@pytest.mark.usefixtures("_patch_tool_directories")
def test_locate_tool_returns_the_tool_on_path_when_none_is_bundled(
    tool_directory: Path,
) -> None:
    tool = tool_directory / "ast-grep.exe"
    tool.touch(mode=0o755)

    assert Path(locate_tool("ast-grep.exe")) == tool


def test_run_inspection_returns_severities_by_rule_id_when_stderr_lists_entity_rules(
    *,
    patch_inspection_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
) -> None:
    patch_inspection_run(
        subprocess.CompletedProcess(
            ["ast-grep"],
            0,
            "",
            "sg: entity|rule|no-print: finalSeverity=Warning\n"
            "sg: entity|rule|no-eval: finalSeverity=Error\n"
            "sg: summary|rule: effectiveRuleCount=2\n",
        )
    )

    outcome = run_inspection(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", enable_all=False
    )

    assert outcome == {"no-print": "warning", "no-eval": "error"}


def test_run_inspection_returns_engine_error_when_exit_is_nonzero(
    *,
    patch_inspection_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
) -> None:
    patch_inspection_run(
        subprocess.CompletedProcess(["ast-grep"], 1, "", "bad sgconfig\n")
    )

    outcome = run_inspection(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", enable_all=False
    )

    assert outcome == EngineError(messages=["bad sgconfig"])


def test_run_inspection_returns_engine_error_when_final_severity_is_missing(
    *,
    patch_inspection_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
) -> None:
    patch_inspection_run(
        subprocess.CompletedProcess(
            ["ast-grep"], 0, "", "sg: entity|rule|no-print: severity=Warning\n"
        )
    )

    outcome = run_inspection(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", enable_all=False
    )

    assert outcome == EngineError(
        messages=["ast-grep --inspect rule line lacks 'finalSeverity'"]
    )


def test_run_json_cannot_say_which_files_apply_when_the_trace_is_incomplete(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
    incomplete_trace: str,
    tmp_path: Path,
) -> None:
    trace = (
        f"{incomplete_trace}\nsg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
    )
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("a"), trace)
    )

    result = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=["a.py"]
    ).run_json()

    assert not isinstance(result.outcome, EngineError)
    assert result.files is None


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

    outcome = (
        AstGrepScan(
            root=tmp_path,
            sgconfig=tmp_path / "sgconfig.yml",
            files=long_file_selection,
        )
        .run_json()
        .outcome
    )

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

    outcome = (
        AstGrepScan(
            root=tmp_path,
            sgconfig=tmp_path / "sgconfig.yml",
            files=long_file_selection,
        )
        .run_json()
        .outcome
    )

    assert outcome == EngineError(messages=["broken rule"])


def test_run_json_returns_engine_error_when_a_batch_crashes_before_listing_files(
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
    ).run_json()

    assert outcome.outcome == EngineError(messages=["thread main panicked"])


def test_run_json_lists_the_applicable_files_when_ast_grep_traces_them(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    tmp_path: Path,
    inspection_trace_case: tuple[str, set[Path] | None],
) -> None:
    trace, files = inspection_trace_case
    patch_batched_run(subprocess.CompletedProcess(["ast-grep"], 0, "", trace))

    result = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=["a.py", "b.js"]
    ).run_json()

    assert result.outcome == []
    assert result.files == files


def test_run_json_does_not_list_applicable_files_when_the_scan_is_full(
    inspection_root: Path,
) -> None:
    result = AstGrepScan(
        root=inspection_root, sgconfig=inspection_root / "sgconfig.yml"
    ).run_json()

    assert not isinstance(result.outcome, EngineError)
    assert {finding.rule for finding in result.outcome} == {"no-debugger"}
    assert result.files is None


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
