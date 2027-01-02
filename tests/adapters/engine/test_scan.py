import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine import AstGrepPreparedScanner
from rulepack.core.models.lint import (
    EngineError,
    FileListTarget,
    FullRootTarget,
    JsonScanFindings,
)
from rulepack.core.ports import PreparedScanner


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
def test_scan_json_cannot_say_which_files_apply_when_the_trace_is_incomplete(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
    incomplete_trace: str,
    scanner: PreparedScanner,
    single_file_target: FileListTarget,
) -> None:
    trace = (
        f"{incomplete_trace}\nsg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
    )
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("a"), trace)
    )

    result = scanner.scan_json(single_file_target)

    assert isinstance(result, JsonScanFindings)
    assert result.files is None


def test_scan_json_merges_findings_when_selection_exceeds_argv_budget(
    *,
    scanner: PreparedScanner,
    batched_target: FileListTarget,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("b"), ""),
    )

    result = scanner.scan_json(batched_target)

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
def test_scan_json_unions_the_applicable_files_when_the_selection_is_batched(
    *,
    scanner: PreparedScanner,
    batched_target: FileListTarget,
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

    result = scanner.scan_json(batched_target)

    assert isinstance(result, JsonScanFindings)
    assert result.files == files


def test_scan_json_lists_files_when_their_names_look_like_trace_syntax(
    inspection_root: Path,
    inspection_scanner: PreparedScanner,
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

    result = inspection_scanner.scan_json(FileListTarget(files=[*names, "notes.md"]))

    assert isinstance(result, JsonScanFindings)
    assert result.files == {Path(name) for name in names}


@pytest.mark.parametrize(
    "failure",
    [(2, "broken rule\n"), (101, "thread main panicked\n")],
    ids=["broken-rule", "crashed-batch"],
)
def test_scan_json_returns_engine_error_when_a_batch_fails(
    *,
    scanner: PreparedScanner,
    batched_target: FileListTarget,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_json: Callable[[str], str],
    failure: tuple[int, str],
) -> None:
    returncode, stderr = failure
    patch_batched_run(
        subprocess.CompletedProcess(["ast-grep"], 0, stream_match_json("a"), ""),
        subprocess.CompletedProcess(["ast-grep"], returncode, "", stderr),
    )

    result = scanner.scan_json(batched_target)

    assert result == EngineError(messages=[stderr.strip()])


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
def test_scan_json_lists_the_applicable_files_when_ast_grep_traces_them(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    inspection_scanner: PreparedScanner,
    trace: str,
    files: set[Path] | None,
) -> None:
    patch_batched_run(subprocess.CompletedProcess(["ast-grep"], 0, "", trace))

    result = inspection_scanner.scan_json(FileListTarget(files=["a.py", "b.js"]))

    assert result == JsonScanFindings(findings=[], files=files)


def test_scan_json_does_not_list_applicable_files_when_the_scan_is_full(
    inspection_scanner: PreparedScanner,
) -> None:
    result = inspection_scanner.scan_json(FullRootTarget(excludes=()))

    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {"no-debugger"}
    assert result.files is None


def test_scan_text_lists_only_the_files_a_rule_applies_to_when_ast_grep_traces_them(
    *,
    inspection_files: list[Path],
    inspection_scanner: PreparedScanner,
) -> None:
    result = inspection_scanner.scan_text(
        FileListTarget(files=[path.name for path in inspection_files])
    )

    assert result.files == {Path("app.js"), Path("page.html"), Path("rule.mdc")}
    assert "no-debugger" in result.stdout
    assert "sg: " not in result.stderr


def test_scan_text_cannot_say_which_files_apply_when_the_sgconfig_cannot_load(
    *, inspection_root: Path
) -> None:
    scanner = AstGrepPreparedScanner(
        root=inspection_root, sgconfig=inspection_root / "missing.yml"
    )

    result = scanner.scan_text(FileListTarget(files=["app.js"]))

    assert not result.ok
    assert result.files is None


def test_scan_text_lists_a_file_when_its_name_starts_with_a_dash(
    inspection_root: Path,
    inspection_scanner: PreparedScanner,
) -> None:
    (inspection_root / "-dashed.js").write_text("debugger\n", encoding="utf-8")

    result = inspection_scanner.scan_text(
        FileListTarget(files=["-dashed.js", "notes.md"])
    )

    assert result.files == {Path("-dashed.js")}


def test_scan_text_reports_the_exit_code_when_ast_grep_writes_nothing(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    scanner: PreparedScanner,
    single_file_target: FileListTarget,
) -> None:
    patch_batched_run(
        subprocess.CompletedProcess(
            ["ast-grep"], 3221225781, "", "sg: summary|project: isProject=true\n"
        )
    )

    result = scanner.scan_text(single_file_target)

    assert result.stderr == "ast-grep scan exited with code 3221225781\n"


@pytest.mark.usefixtures("_patch_run_with_killed_batch")
def test_scan_text_reports_the_exit_code_when_a_batch_is_killed(
    scanner: PreparedScanner,
    batched_target: FileListTarget,
) -> None:
    report = scanner.scan_text(batched_target)

    assert not report.ok
    assert report.stderr == "ast-grep scan exited with code -9\n"


@pytest.mark.usefixtures("_patch_run_with_killed_batch")
def test_scan_json_returns_the_exit_code_when_a_batch_is_killed(
    scanner: PreparedScanner,
    batched_target: FileListTarget,
) -> None:
    result = scanner.scan_json(batched_target)

    assert result == EngineError(messages=["ast-grep scan exited with code -9"])


def test_scan_json_excludes_by_glob_when_a_pattern_has_a_globstar_or_one_star(
    inspection_root: Path,
    inspection_scanner: PreparedScanner,
) -> None:
    for name in ("generated.js", "sub/generated.js", "src/bad.js", "src/sub/bad.js"):
        path = inspection_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("debugger\n", encoding="utf-8")

    result = inspection_scanner.scan_json(
        FullRootTarget(excludes=("**/generated.js", "src/*.js", "*.mdc"))
    )

    assert isinstance(result, JsonScanFindings)
    assert {Path(finding.file).as_posix() for finding in result.findings} == {
        "app.js",
        "page.html",
        "src/sub/bad.js",
    }


def test_scan_json_returns_engine_error_when_the_output_is_unusable(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    scanner: PreparedScanner,
    single_file_target: FileListTarget,
    unusable_scan: tuple[subprocess.CompletedProcess[str], str],
) -> None:
    completed, message = unusable_scan
    patch_batched_run(completed)

    assert scanner.scan_json(single_file_target) == EngineError(messages=[message])


def test_scan_json_scans_every_file_when_names_exceed_one_command_line(
    *,
    many_long_javascript_files: list[str],
    inspection_scanner: PreparedScanner,
) -> None:
    result = inspection_scanner.scan_json(
        FileListTarget(files=many_long_javascript_files)
    )

    assert isinstance(result, JsonScanFindings)
    assert sorted(finding.file for finding in result.findings) == (
        many_long_javascript_files
    )


def test_scan_json_launches_ast_grep_once_for_a_file_when_it_collects_findings(
    caplog: pytest.LogCaptureFixture,
    inspection_scanner: PreparedScanner,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="rulepack.adapters.engine"):
        inspection_scanner.scan_json(FileListTarget(files=["app.js"]))

    launches = [
        message
        for message in caplog.messages
        if message.startswith("run: ") and message.endswith(" app.js")
    ]
    assert len(launches) == 1
