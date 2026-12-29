import contextlib
import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine import ChecksRoot
from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.core.lint import run_lint_scan
from rulepack.core.lint.scan import build_scan_target
from rulepack.core.models.lint import (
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
)
from rulepack.core.ports import LintPorts
from tests.helpers.integration import PROJECT_STORE

from .helpers import BuildJsonEngine


@pytest.mark.usefixtures("_patch_tool_directories")
def test_lint_reports_a_failed_scan_when_ast_grep_is_missing(
    *,
    lint_sandbox: Path,
    lint_ports: LintPorts,
) -> None:
    result = run_lint_scan(
        run=TextLintRun(config=PROJECT_STORE.resolve_config(start=lint_sandbox)),
        ports=lint_ports,
    ).step

    assert isinstance(result, StepFailedError)
    assert "'ast-grep' was not found" in result.messages[0]


def test_scan_passes_when_it_found_nothing(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    lint_ports: LintPorts,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[]))

    assert (
        run_lint_scan(
            run=findings_run,
            ports=replace(lint_ports, engine=engine),
        ).step
        == StepPassed()
    )


def test_scan_fails_when_it_found_a_finding_at_any_severity(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    finding_at_each_severity: Finding,
    lint_ports: LintPorts,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[finding_at_each_severity]))

    result = run_lint_scan(run=findings_run, ports=replace(lint_ports, engine=engine))

    assert result.step == StepFailedFindings(findings=[finding_at_each_severity])


def test_scan_fails_with_the_engine_messages_when_ast_grep_errors(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    lint_ports: LintPorts,
) -> None:
    engine = build_json_engine(EngineError(messages=["error: bad rule"]))

    result = run_lint_scan(run=findings_run, ports=replace(lint_ports, engine=engine))

    assert result.step == StepFailedError(messages=["error: bad rule"])


def test_scan_is_skipped_when_no_rule_applies_to_the_selected_files(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    lint_sandbox: Path,
    lint_ports: LintPorts,
) -> None:
    engine = build_json_engine(JsonScanFindings(findings=[], files=set()))
    selection = ExplicitFiles(files=[lint_sandbox / "notes.md"])

    result = run_lint_scan(
        run=findings_run.model_copy(update={"selection": selection}),
        ports=replace(lint_ports, engine=engine),
    )

    assert result == FindingsLintResult(
        step=StepSkipped(reason="no files to scan"), selection=EmptySelection()
    )


def test_text_scan_is_skipped_when_no_rule_applies_to_the_selected_files(
    *,
    lint_sandbox: Path,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
    lint_ports: LintPorts,
) -> None:
    report = TextScanResult(ok=True, stdout="", stderr="", files=set())
    project = replace(fake_project, scanner=replace(fake_scanner, text=report))
    run = TextLintRun(
        config=PROJECT_STORE.resolve_config(start=lint_sandbox),
        selection=ExplicitFiles(files=[lint_sandbox / "notes.md"]),
    )

    result = run_lint_scan(
        run=run,
        ports=replace(lint_ports, engine=replace(fake_engine, project=project)),
    )

    assert result.step == StepSkipped(reason="no files to scan")


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_scan_loads_the_project_checks_config_once_when_rules_collide(
    *,
    locked_consumer: Path,
    lint_ports: LintPorts,
) -> None:
    config = PROJECT_STORE.resolve_config(start=locked_consumer)

    with patch.object(ChecksRoot, "load", wraps=ChecksRoot.load) as load:
        run_lint_scan(
            run=TextLintRun(config=config),
            ports=lint_ports,
        )

    loaded = [call.kwargs["checks_dir"] for call in load.call_args_list]
    assert loaded.count(config.checks_dir) == 1


def test_scan_observes_each_phase_when_it_runs(
    *,
    findings_run: FindingsLintRun,
    build_json_engine: BuildJsonEngine,
    lint_ports: LintPorts,
) -> None:
    phases: list[str] = []

    def observe(name: str) -> contextlib.AbstractContextManager[None]:
        phases.append(name)
        return contextlib.nullcontext()

    engine = build_json_engine(JsonScanFindings(findings=[]))
    assert not phases

    run_lint_scan(
        run=findings_run,
        ports=replace(lint_ports, engine=engine, observe_phase=observe),
    )

    assert phases == ["packs", "merged_config", "engine"]


def test_scan_target_climbs_out_of_the_root_when_a_file_is_outside_it(
    lint_sandbox: Path,
) -> None:
    config = PROJECT_STORE.resolve_config(start=lint_sandbox)
    outside = config.root.parent / "outside.py"

    target = build_scan_target(config, selection=ExplicitFiles(files=[outside]))

    assert target == FileListTarget(files=[str(Path("..", "outside.py"))])


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_scan_says_so_when_the_repo_check_replaces_a_pack_check(
    *,
    locked_consumer: Path,
    lint_ports: LintPorts,
    caplog: pytest.LogCaptureFixture,
) -> None:
    config = PROJECT_STORE.resolve_config(start=locked_consumer)

    with caplog.at_level(logging.INFO):
        result = run_lint_scan(run=TextLintRun(config=config), ports=lint_ports)

    assert result.step == StepPassed()
    assert "the repo's check sample-error replaces the pack check" in caplog.text


def test_scan_launches_ast_grep_once_for_a_file_when_it_collects_findings(
    *,
    findings_run: FindingsLintRun,
    lint_sandbox: Path,
    lint_ports: LintPorts,
    caplog: pytest.LogCaptureFixture,
) -> None:
    target = lint_sandbox / "target.py"
    target.write_text("print(1)\n", encoding="utf-8")
    run = findings_run.model_copy(update={"selection": ExplicitFiles(files=[target])})

    # The engine logs each command it runs.
    with caplog.at_level(logging.DEBUG, logger="rulepack.adapters.engine"):
        run_lint_scan(run=run, ports=lint_ports)

    launches = [
        message
        for message in caplog.messages
        if message.startswith("run: ") and message.endswith(" target.py")
    ]
    assert len(launches) == 1


def test_changed_lines_scan_finds_nothing_when_nothing_changed(
    find_changed_line_locations: Callable[[], list[tuple[str, int]]],
) -> None:
    assert find_changed_line_locations() == []


def test_changed_lines_scan_keeps_every_finding_when_there_is_no_commit(
    *,
    unborn_file: Path,
    find_changed_line_locations: Callable[[], list[tuple[str, int]]],
) -> None:
    assert ("target.py", 2) not in find_changed_line_locations()

    unborn_file.write_text("x = 1\nprint(1)\n", encoding="utf-8")

    assert ("target.py", 2) in find_changed_line_locations()
