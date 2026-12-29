from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.core.models.lint import (
    EmptySelection,
    EngineError,
    ExplicitFiles,
    Finding,
    FindingsLintResult,
    FindingsLintRun,
    JsonScanFindings,
    StepFailedError,
    StepFailedFindings,
    StepPassed,
    StepSkipped,
    TextLintRun,
)
from rulepack.core.ports import SourceVcs, WorkspaceVcs
from rulepack.lint import run_lint_scan

from .helpers import PatchJsonScan


@pytest.mark.usefixtures("_patch_tool_directories")
def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    *, lint_sandbox: Path, workspace_vcs: WorkspaceVcs, source_vcs: SourceVcs
) -> None:
    result = run_lint_scan(
        run=TextLintRun(config=resolve_config(start=lint_sandbox)),
        workspace=workspace_vcs,
        sources=source_vcs,
    ).step

    assert isinstance(result, StepFailedError)
    assert "'ast-grep' was not found" in result.messages[0]


def test_scan_passes_when_it_found_nothing(
    *,
    findings_run: FindingsLintRun,
    patch_json_scan: PatchJsonScan,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
) -> None:
    patch_json_scan(JsonScanFindings(findings=[]))

    assert (
        run_lint_scan(
            run=findings_run,
            workspace=workspace_vcs,
            sources=source_vcs,
        ).step
        == StepPassed()
    )


def test_scan_fails_when_it_found_a_finding_at_any_severity(
    *,
    findings_run: FindingsLintRun,
    patch_json_scan: PatchJsonScan,
    finding_at_each_severity: Finding,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
) -> None:
    patch_json_scan(JsonScanFindings(findings=[finding_at_each_severity]))

    result = run_lint_scan(
        run=findings_run, workspace=workspace_vcs, sources=source_vcs
    )

    assert result.step == StepFailedFindings(findings=[finding_at_each_severity])


def test_scan_fails_with_the_engine_messages_when_ast_grep_errors(
    *,
    findings_run: FindingsLintRun,
    patch_json_scan: PatchJsonScan,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
) -> None:
    patch_json_scan(EngineError(messages=["error: bad rule"]))

    result = run_lint_scan(
        run=findings_run, workspace=workspace_vcs, sources=source_vcs
    )

    assert result.step == StepFailedError(messages=["error: bad rule"])


def test_scan_is_skipped_when_no_rule_applies_to_the_selected_files(
    *,
    findings_run: FindingsLintRun,
    patch_json_scan: PatchJsonScan,
    lint_sandbox: Path,
    workspace_vcs: WorkspaceVcs,
    source_vcs: SourceVcs,
) -> None:
    patch_json_scan(JsonScanFindings(findings=[], files=set()))
    selection = ExplicitFiles(files=[lint_sandbox / "notes.md"])

    result = run_lint_scan(
        run=findings_run.model_copy(update={"selection": selection}),
        workspace=workspace_vcs,
        sources=source_vcs,
    )

    assert result == FindingsLintResult(
        step=StepSkipped(reason="no files to scan"), selection=EmptySelection()
    )
