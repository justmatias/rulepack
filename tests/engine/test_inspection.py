import subprocess
from collections.abc import Callable
from pathlib import Path

from rulepack.engine import EngineError, run_inspection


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


def test_run_inspection_reports_the_exit_code_when_ast_grep_writes_nothing(
    *,
    patch_inspection_run: Callable[[subprocess.CompletedProcess[str]], None],
    tmp_path: Path,
) -> None:
    patch_inspection_run(
        subprocess.CompletedProcess(
            ["ast-grep"], 3221225781, "", "sg: summary|project: isProject=true\n"
        )
    )

    outcome = run_inspection(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", enable_all=False
    )

    assert outcome == EngineError(
        messages=["ast-grep scan exited with code 3221225781"]
    )
