import sys
from pathlib import Path
from typing import Annotated, assert_never

import typer

from rulepack.adapters.runtime import measure_phase
from rulepack.cli.output import write_output, write_to_stream
from rulepack.cli.report import StepJsonOutput, log_step_messages, report_results
from rulepack.config import find_user_rules, resolve_config
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import (
    Finding,
    FindingsLintResult,
    FindingsLintRun,
    LintRun,
    ScanSelection,
    TextLintResult,
    TextLintRun,
    find_diff_base,
    list_findings,
)
from rulepack.core.ports import (
    DEFAULT_BASE_REFS,
    RuleEngine,
    SourceVcs,
    WorkspaceVcs,
)
from rulepack.core.shared import collapse_text
from rulepack.injections import build_container
from rulepack.lint import run_lint_scan, select_scan

Changed = Annotated[
    bool,
    typer.Option("--changed", help="Scan only the files changed against the base ref."),
]
Files = Annotated[
    list[Path] | None,
    typer.Argument(metavar="FILE", help="Scan only the listed files."),
]
BaseRef = Annotated[
    str | None,
    typer.Option(
        "--base-ref",
        help=(
            "With --changed: compare against this ref (default: the first of "
            f"{', '.join(DEFAULT_BASE_REFS)} that exists)."
        ),
    ),
]
ChangedLinesOnly = Annotated[
    bool,
    typer.Option(
        "--changed-lines",
        help="With --changed: report only findings on changed lines.",
    ),
]
PersonalRules = Annotated[
    bool,
    typer.Option(
        "--personal-rules",
        help="Also load personal rules from ~/.config/rulepack/lint/rules/.",
    ),
]


def format_finding(finding: Finding) -> str:
    """One line in the shape of ast-grep's `--report-style short`."""
    message = collapse_text(finding.message)
    return (
        f"{finding.file}:{finding.line}:{finding.column}: "
        f"{finding.severity}[{finding.rule}]: {message}\n"
    )


def write_findings(findings: list[Finding]) -> None:
    """Print one line per finding, ordered by path, line and column."""
    ordered = sorted(
        findings,
        key=lambda finding: (finding.file, finding.line, finding.column),
    )
    write_output("".join(format_finding(finding) for finding in ordered))


def build_lint_run(
    *,
    config: ResolvedConfig,
    selection: ScanSelection,
    json_output: bool,
    changed_lines_only: bool,
) -> LintRun:
    """ast-grep's own report, unless the command needs the findings."""
    if not json_output and not changed_lines_only:
        return TextLintRun(config=config, selection=selection)
    return FindingsLintRun(
        config=config,
        selection=selection,
        changed_lines_base=find_diff_base(selection) if changed_lines_only else None,
    )


def scan(  # pylint: disable=too-many-arguments  # one parameter per CLI option
    *,
    changed: Changed = False,
    files: Files = None,
    base_ref: BaseRef = None,
    changed_lines_only: ChangedLinesOnly = False,
    personal_rules: PersonalRules = False,
    json_output: StepJsonOutput = False,
) -> None:
    """Scan the repo with its own checks and the selected packs' checks.

    Findings fail lint at every severity.
    """
    if changed and files is not None:
        raise typer.BadParameter(
            "--changed can't be combined with file paths", param_hint="--changed"
        )
    if base_ref is not None and not changed:
        raise typer.BadParameter("--base-ref needs --changed", param_hint="--base-ref")
    if changed_lines_only and not changed:
        raise typer.BadParameter(
            "--changed-lines needs --changed", param_hint="--changed-lines"
        )
    with measure_phase("config"):
        config = resolve_config()
    container = build_container()
    workspace = container.get(WorkspaceVcs)
    run = build_lint_run(
        config=config,
        selection=select_scan(
            config=config,
            vcs=workspace,
            files=files,
            changed=changed,
            base_ref=base_ref,
        ),
        json_output=json_output,
        changed_lines_only=changed_lines_only,
    )
    user_rules = find_user_rules() if personal_rules else None
    result = run_lint_scan(
        run=run,
        workspace=workspace,
        sources=container.get(SourceVcs),
        engine=container.get(RuleEngine),
        user_rules=user_rules,
    )
    match result:
        case TextLintResult(report=report):
            if report:
                write_output(report.stdout)
                write_to_stream(sys.stderr, report.stderr)
        case FindingsLintResult(step=step):
            # Without --json, only --changed-lines collects findings.
            if not json_output:
                log_step_messages(step)
                write_findings(list_findings(step))
        case _ as unreachable:
            assert_never(unreachable)
    if not report_results(
        command="lint", results={"scan": result.step}, json_output=json_output
    ):
        raise typer.Exit(1)
