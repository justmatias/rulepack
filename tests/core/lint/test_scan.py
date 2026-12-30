import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.errors import ToolNotFoundError
from rulepack.core.lint import run_lint_scan
from rulepack.core.lint.scan import build_scan_target
from rulepack.core.models.config import (
    PackReference,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EmptySelection,
    EngineError,
    ExplicitFiles,
    FileListTarget,
    Finding,
    FindingsLintResult,
    FindingsLintRun,
    JsonScanFindings,
    StepFailedError,
    StepFailedFindings,
    StepPassed,
    StepSkipped,
    TextLintRun,
    TextScanResult,
    find_diff_base,
    list_findings,
)
from rulepack.core.ports import LintDeps
from tests.conftest import FindingFactory
from tests.helpers.pure import build_rule_document

from .helpers import BuildJsonEngine


def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    *,
    make_config: Callable[..., ResolvedConfig],
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
    fake_lint_deps: LintDeps,
) -> None:
    scanner = replace(
        fake_scanner, scan_error=ToolNotFoundError("'ast-grep' was not found")
    )
    engine = replace(fake_engine, project=replace(fake_project, scanner=scanner))

    result = run_lint_scan(
        run=TextLintRun(config=make_config()),
        deps=replace(fake_lint_deps, engine=engine),
    ).step

    assert isinstance(result, StepFailedError)
    assert "'ast-grep' was not found" in result.messages[0]


def test_scan_passes_when_it_found_nothing(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    fake_lint_deps: LintDeps,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[]))

    assert (
        run_lint_scan(
            run=findings_run,
            deps=replace(fake_lint_deps, engine=engine),
        ).step
        == StepPassed()
    )


def test_scan_fails_when_it_found_a_finding_at_any_severity(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    finding_at_each_severity: Finding,
    fake_lint_deps: LintDeps,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[finding_at_each_severity]))

    result = run_lint_scan(
        run=findings_run, deps=replace(fake_lint_deps, engine=engine)
    )

    assert result.step == StepFailedFindings(findings=[finding_at_each_severity])


def test_scan_fails_with_the_engine_messages_when_ast_grep_errors(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    fake_lint_deps: LintDeps,
) -> None:
    engine = build_json_engine(EngineError(messages=["error: bad rule"]))

    result = run_lint_scan(
        run=findings_run, deps=replace(fake_lint_deps, engine=engine)
    )

    assert result.step == StepFailedError(messages=["error: bad rule"])


def test_scan_is_skipped_when_no_rule_applies_to_the_selected_files(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    project_root: Path,
    fake_lint_deps: LintDeps,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[], files=set()))
    selection = ExplicitFiles(files=[project_root / "notes.md"])

    result = run_lint_scan(
        run=findings_run.model_copy(update={"selection": selection}),
        deps=replace(fake_lint_deps, engine=engine),
    )

    assert result == FindingsLintResult(
        step=StepSkipped(reason="no files to scan"), selection=EmptySelection()
    )


def test_text_scan_is_skipped_when_no_rule_applies_to_the_selected_files(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_lint_deps: LintDeps,
) -> None:
    report = TextScanResult(ok=True, stdout="", stderr="", files=set())
    scanner = FakePreparedScanner(
        text=report, json=JsonScanFindings(findings=[]), severities={}
    )
    project = replace(fake_project, scanner=scanner)
    run = TextLintRun(
        config=make_config(),
        selection=ExplicitFiles(files=[project_root / "notes.md"]),
    )

    result = run_lint_scan(
        run=run,
        deps=replace(fake_lint_deps, engine=replace(fake_engine, project=project)),
    )

    assert result.step == StepSkipped(reason="no files to scan")


def test_scan_target_climbs_out_of_the_root_when_a_file_is_outside_it(
    make_config: Callable[..., ResolvedConfig],
) -> None:
    config = make_config()
    outside = config.root.parent / "outside.py"

    target = build_scan_target(config, selection=ExplicitFiles(files=[outside]))

    assert target == FileListTarget(files=[str(Path("..", "outside.py"))])


def test_scan_says_so_when_the_repo_check_replaces_a_pack_check(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    fake_engine: FakeRuleEngine,
    fake_lint_deps: LintDeps,
    caplog: pytest.LogCaptureFixture,
) -> None:
    config = make_config(
        values=ProjectConfig(
            packs=[PackReference.parse("team/core")],
            sources={"team": PathSource(path=project_root / "source")},
        )
    )
    local_doc = build_rule_document("sample-error")
    project = FakeLoadedChecks(
        documents=((project_root / "lint" / "rules" / "local.yml", local_doc),),
        local_severities={"sample-error": "error"},
        scanner=FakePreparedScanner(
            text=TextScanResult(ok=True, stdout="", stderr=""),
            json=JsonScanFindings(findings=[]),
            severities={},
        ),
    )
    deps = replace(fake_lint_deps, engine=replace(fake_engine, project=project))

    with caplog.at_level(logging.INFO):
        result = run_lint_scan(run=TextLintRun(config=config), deps=deps)

    assert result.step == StepPassed()
    assert "the repo's check sample-error replaces the pack check" in caplog.text


def test_changed_lines_scan_finds_nothing_when_nothing_changed(
    *,
    findings_run: FindingsLintRun,
    fake_lint_deps: LintDeps,
) -> None:
    selection = EmptySelection()
    run = findings_run.model_copy(
        update={
            "selection": selection,
            "changed_lines_base": find_diff_base(selection),
        }
    )

    result = run_lint_scan(run=run, deps=fake_lint_deps)

    assert list_findings(result.step) == []
    assert result.step == StepSkipped(reason="no files to scan")


def test_changed_lines_scan_keeps_only_touched_findings_when_diff_base_is_set(
    *,
    project_root: Path,
    findings_run: FindingsLintRun,
    finding_factory: type[FindingFactory],
    build_json_engine: BuildJsonEngine,
    fake_lint_deps: LintDeps,
) -> None:
    untouched = finding_factory.build(file="target.py", line=1)
    touched = finding_factory.build(file="target.py", line=2)
    selection = ChangedSelection(files=[project_root / "target.py"], diff_base="HEAD")
    vcs = FakeWorkspaceVcs(
        changes=selection,
        changed_lines=ChangedLines(ranges={"target.py": [(2, 2)]}),
    )
    run = findings_run.model_copy(
        update={
            "selection": selection,
            "changed_lines_base": find_diff_base(selection),
        }
    )
    deps = replace(
        fake_lint_deps,
        vcs=vcs,
        engine=build_json_engine(JsonScanFindings(findings=[untouched, touched])),
    )

    result = run_lint_scan(run=run, deps=deps)

    assert [(f.file, f.line) for f in list_findings(result.step)] == [("target.py", 2)]


def test_changed_lines_scan_keeps_every_finding_when_there_is_no_commit(
    *,
    project_root: Path,
    findings_run: FindingsLintRun,
    finding_factory: type[FindingFactory],
    build_json_engine: BuildJsonEngine,
    fake_lint_deps: LintDeps,
) -> None:
    finding = finding_factory.build(file="target.py", line=2)
    selection = ChangedSelection(files=[project_root / "target.py"], diff_base=None)
    run = findings_run.model_copy(
        update={
            "selection": selection,
            "changed_lines_base": find_diff_base(selection),
        }
    )
    deps = replace(
        fake_lint_deps,
        engine=build_json_engine(JsonScanFindings(findings=[finding])),
    )

    result = run_lint_scan(run=run, deps=deps)

    assert [(f.file, f.line) for f in list_findings(result.step)] == [("target.py", 2)]


def test_scan_keeps_an_explicit_file_when_it_is_on_another_drive(
    *,
    findings_run: FindingsLintRun,
    file_on_another_drive: Path,
    finding_factory: type[FindingFactory],
    build_json_engine: BuildJsonEngine,
    fake_lint_deps: LintDeps,
) -> None:
    finding = finding_factory.build(file=str(file_on_another_drive), line=1)
    selection = ExplicitFiles(files=[file_on_another_drive])
    run = findings_run.model_copy(update={"selection": selection})
    engine = build_json_engine(
        JsonScanFindings(findings=[finding], files={file_on_another_drive})
    )

    result = run_lint_scan(run=run, deps=replace(fake_lint_deps, engine=engine))

    assert isinstance(result.step, StepFailedFindings)
    assert result.selection == selection
    assert [Path(item.file) for item in result.step.findings] == [file_on_another_drive]
