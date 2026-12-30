import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine import AstGrepScan
from rulepack.core.models.lint import (
    EngineError,
    FileListTarget,
    FullRootTarget,
    JsonScanFindings,
)


@pytest.mark.parametrize(
    "incomplete_trace",
    [
        "sg: malformed",
        "sg: entity|file|app.py: appliedRuleCount=unknown",
        "sg: entity|file|app.py: language=Python,ruleCount=1",
        "",
    ],
    ids=["malformed", "unreadable-count", "no-count", "matches-without-files"],
)
def test_run_json_cannot_say_which_files_apply_when_the_trace_is_incomplete(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
    incomplete_trace: str,
    single_file_scan: AstGrepScan,
) -> None:
    trace = (
        f"{incomplete_trace}\nsg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
    )
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("a"), trace)
    )

    result = single_file_scan.run_json()

    assert isinstance(result, JsonScanFindings)
    assert result.files is None


def test_run_json_scan_merges_findings_when_selection_exceeds_argv_budget(
    *,
    batched_scan: AstGrepScan,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("b"), ""),
    )

    result = batched_scan.run_json()

    assert isinstance(result, JsonScanFindings)
    assert [finding.rule for finding in result.findings] == ["a", "b"]


@pytest.mark.parametrize(
    ("second_trace", "files"),
    [
        (
            (
                "sg: entity|file|b.py: appliedRuleCount=1\n"
                "sg: summary|file: scannedFileCount=1\n"
            ),
            {Path("a.py"), Path("b.py")},
        ),
        ("sg: entity|file|b.py: appliedRuleCount=1\n", None),
    ],
    ids=["all-traced", "one-without-summary"],
)
def test_run_json_unions_the_applicable_files_when_the_selection_is_batched(
    *,
    batched_scan: AstGrepScan,
    patch_batched_run: Callable[..., list[list[str]]],
    second_trace: str,
    files: set[Path] | None,
) -> None:
    first_trace = (
        "sg: entity|file|a.py: appliedRuleCount=1\n"
        "sg: summary|file: scannedFileCount=1\n"
    )
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, "", first_trace),
        subprocess.CompletedProcess(["ast-grep"], 0, "", second_trace),
    )

    result = batched_scan.run_json()

    assert isinstance(result, JsonScanFindings)
    assert result.files == files


def test_run_json_lists_files_when_their_names_look_like_trace_syntax(
    inspection_root: Path,
) -> None:
    names = [
        "with space.js",
        "comma,name.js",
        "equals=name.js",
        "ñandú-日本.js",
        *([] if sys.platform == "win32" else ["colon: name.js", "pipe|name.js"]),
    ]
    for name in names:
        (inspection_root / name).write_text("debugger\n", encoding="utf-8")

    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        target=FileListTarget(files=[*names, "notes.md"]),
    ).run_json()

    assert isinstance(result, JsonScanFindings)
    assert result.files == {Path(name) for name in names}


def test_run_json_scan_returns_engine_error_when_a_batch_fails(
    *,
    batched_scan: AstGrepScan,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 2, "", "broken rule\n"),
    )

    result = batched_scan.run_json()

    assert result == EngineError(messages=["broken rule"])


def test_run_json_returns_engine_error_when_a_batch_crashes_before_listing_files(
    *,
    batched_scan: AstGrepScan,
    patch_batched_run: Callable[..., list[list[str]]],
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

    result = batched_scan.run_json()

    assert result == EngineError(messages=["thread main panicked"])


@pytest.mark.parametrize(
    ("trace", "files"),
    [
        (
            (
                "sg: entity|rule|no-print: finalSeverity=Error\n"
                "sg: entity|file|a.py: language=Python,appliedRuleCount=1,parseTime=3ms\n"
                "sg: entity|file|b.js: language=JavaScript,appliedRuleCount=0\n"
                "sg: entity|file|c.html: language=Html,appliedRuleCount=0\n"
                "sg: entity|file|c.html: language=JavaScript,appliedRuleCount=1\n"
                "sg: summary|file: scannedFileCount=3,skippedFileCount=0\n"
            ),
            {Path("a.py"), Path("c.html")},
        ),
        ("sg: entity|file|a.py: language=Python,appliedRuleCount=1\n", None),
        ("", None),
    ],
    ids=["traced", "no-summary", "no-trace"],
)
def test_run_json_lists_the_applicable_files_when_ast_grep_traces_them(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    tmp_path: Path,
    trace: str,
    files: set[Path] | None,
) -> None:
    patch_batched_run(subprocess.CompletedProcess(["ast-grep"], 0, "", trace))

    result = AstGrepScan(
        root=tmp_path,
        sgconfig=tmp_path / "sgconfig.yml",
        target=FileListTarget(files=["a.py", "b.js"]),
    ).run_json()

    assert result == JsonScanFindings(findings=[], files=files)


def test_run_json_does_not_list_applicable_files_when_the_scan_is_full(
    inspection_root: Path,
) -> None:
    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        target=FullRootTarget(excludes=()),
    ).run_json()

    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {"no-debugger"}
    assert result.files is None


def test_run_text_lists_only_the_files_a_rule_applies_to_when_ast_grep_traces_them(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        target=FileListTarget(files=[path.name for path in inspection_files]),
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
        target=FileListTarget(files=["app.js"]),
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
        target=FileListTarget(files=["-dashed.js", "notes.md"]),
    ).run_text()

    assert result.files == {Path("-dashed.js")}


def test_run_text_reports_the_exit_code_when_ast_grep_writes_nothing(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    single_file_scan: AstGrepScan,
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(
            ["ast-grep"], 3221225781, "", "sg: summary|project: isProject=true\n"
        )
    )

    result = single_file_scan.run_text()

    assert result.stderr == "ast-grep scan exited with code 3221225781\n"


@pytest.mark.usefixtures("_patch_run_with_killed_batch")
def test_run_text_reports_the_exit_code_when_a_batch_is_killed(
    batched_scan: AstGrepScan,
) -> None:
    report = batched_scan.run_text()

    assert not report.ok
    assert report.stderr == "ast-grep scan exited with code -9\n"


@pytest.mark.usefixtures("_patch_run_with_killed_batch")
def test_run_json_returns_the_exit_code_when_a_batch_is_killed(
    batched_scan: AstGrepScan,
) -> None:
    result = batched_scan.run_json()

    assert result == EngineError(messages=["ast-grep scan exited with code -9"])


def test_run_json_excludes_by_glob_when_a_pattern_has_a_globstar_or_one_star(
    inspection_root: Path,
) -> None:
    for name in ("generated.js", "sub/generated.js", "src/bad.js", "src/sub/bad.js"):
        path = inspection_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("debugger\n", encoding="utf-8")

    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        target=FullRootTarget(excludes=("**/generated.js", "src/*.js", "*.mdc")),
    ).run_json()

    assert isinstance(result, JsonScanFindings)
    assert {Path(finding.file).as_posix() for finding in result.findings} == {
        "app.js",
        "page.html",
        "src/sub/bad.js",
    }


def test_run_json_returns_engine_error_when_the_output_is_unusable(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    single_file_scan: AstGrepScan,
    unusable_scan: tuple[subprocess.CompletedProcess[str], str],
) -> None:
    completed, message = unusable_scan
    patch_batched_run(completed)

    assert single_file_scan.run_json() == EngineError(messages=[message])


def test_run_json_scans_every_file_when_names_exceed_one_command_line(
    *, inspection_root: Path, many_long_javascript_files: list[str]
) -> None:
    result = AstGrepScan(
        root=inspection_root,
        sgconfig=inspection_root / "sgconfig.yml",
        target=FileListTarget(files=many_long_javascript_files),
    ).run_json()

    assert isinstance(result, JsonScanFindings)
    assert sorted(finding.file for finding in result.findings) == (
        many_long_javascript_files
    )


def test_run_json_launches_ast_grep_once_for_a_file_when_it_collects_findings(
    inspection_root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="rulepack.adapters.engine"):
        AstGrepScan(
            root=inspection_root,
            sgconfig=inspection_root / "sgconfig.yml",
            target=FileListTarget(files=["app.js"]),
        ).run_json()

    launches = [
        message
        for message in caplog.messages
        if message.startswith("run: ") and message.endswith(" app.js")
    ]
    assert len(launches) == 1
