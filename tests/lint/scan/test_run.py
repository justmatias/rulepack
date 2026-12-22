from pathlib import Path

import pytest

from rulepack.config import ConfigError, resolve_config
from rulepack.engine import EMPTY_SARIF_DOCUMENT
from rulepack.lint import LintError, LintRun, ScanSelection, run_lint_scan


@pytest.mark.usefixtures("_write_stale_sarif_report", "_interrupt_scan_engine")
def test_lint_scan_removes_the_old_report_when_the_scan_is_interrupted(
    lint_sandbox: Path, sarif_path: Path
) -> None:
    assert sarif_path.is_file()
    run = LintRun(config=resolve_config(start=lint_sandbox), sarif_path=sarif_path)

    with pytest.raises(KeyboardInterrupt):
        run_lint_scan(run)

    assert not sarif_path.exists()


@pytest.mark.usefixtures("_write_stale_sarif_report")
def test_lint_scan_removes_the_old_report_when_opening_the_config_fails(
    lint_sandbox: Path, sarif_path: Path
) -> None:
    assert sarif_path.is_file()
    (lint_sandbox / "empty-source").mkdir()
    (lint_sandbox / ".rulepack.toml").write_text(
        'packs = ["local/missing"]\n[sources.local]\npath = "empty-source"\n',
        encoding="utf-8",
    )
    run = LintRun(config=resolve_config(start=lint_sandbox), sarif_path=sarif_path)

    with pytest.raises(ConfigError, match=r"packs\.toml"):
        run_lint_scan(run)

    assert not sarif_path.exists()


def test_lint_scan_keeps_the_project_config_when_it_is_the_report_destination(
    lint_sandbox: Path,
) -> None:
    config_file = lint_sandbox / ".rulepack.toml"
    original = config_file.read_bytes()
    run = LintRun(config=resolve_config(start=lint_sandbox), sarif_path=config_file)

    with pytest.raises(LintError, match="is the project config"):
        run_lint_scan(run)

    assert config_file.read_bytes() == original


def test_lint_scan_keeps_a_selected_sarif_file_when_it_is_the_report_destination(
    lint_sandbox: Path,
) -> None:
    report = lint_sandbox / "report.json"
    report.write_text(EMPTY_SARIF_DOCUMENT, encoding="utf-8")
    (lint_sandbox / "lint" / "rules" / "json-rule.yml").write_text(
        "id: check-json\nlanguage: json\nseverity: warning\n"
        "message: found\nrule:\n  pattern: '\"2.1.0\"'\n",
        encoding="utf-8",
    )
    original = report.read_bytes()
    run = LintRun(
        config=resolve_config(start=lint_sandbox),
        selection=ScanSelection(files=[report]),
        sarif_path=report,
    )

    with pytest.raises(LintError, match="is a selected file"):
        run_lint_scan(run)

    assert report.read_bytes() == original


@pytest.mark.usefixtures("_patch_tool_directories")
def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    lint_sandbox: Path,
) -> None:
    result = run_lint_scan(LintRun(config=resolve_config(start=lint_sandbox)))

    assert not result.ok
    assert "'ast-grep' was not found" in result.messages[0]
