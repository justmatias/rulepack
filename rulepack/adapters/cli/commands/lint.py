import sys
from pathlib import Path
from typing import Annotated, assert_never

import typer

from rulepack.adapters.runtime import measure_phase
from rulepack.core.lint import (
    run_lint_scan,
    select_changed_files,
    select_files,
)
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import (
    Finding,
    FindingsLintResult,
    FindingsLintRun,
    FullScan,
    LintRun,
    ScanSelection,
    TextLintResult,
    TextLintRun,
    find_diff_base,
    list_findings,
)
from rulepack.core.ports import DEFAULT_BASE_REFS, LintDeps
from rulepack.core.shared import collapse_text
from rulepack.injections import build_lint_deps

# Intra-package imports within adapters/cli (absolute imports are deep imports).
# ast-grep-ignore: no-parent-relative-import
from ..output import write_output, write_to_stream

# ast-grep-ignore: no-parent-relative-import
from ..report import StepJsonOutput, report_step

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
    message = collapse_text(finding.message)
    return (
        f"{finding.file}:{finding.line}:{finding.column}: "
        f"{finding.severity}[{finding.rule}]: {message}\n"
    )


def write_findings(findings: list[Finding]) -> None:
    ordered = sorted(
        findings,
        key=lambda finding: (finding.file, finding.line, finding.column),
    )
    write_output("".join(format_finding(finding) for finding in ordered))


def select_scan(
    *,
    config: ResolvedConfig,
    deps: LintDeps,
    files: list[Path] | None,
    changed: bool,
    base_ref: str | None,
) -> ScanSelection:
    projects = deps.packs.projects
    if files is not None:
        return select_files(config=config, paths=files, projects=projects)
    if changed:
        return select_changed_files(
            config=config, base_ref=base_ref, vcs=deps.vcs, projects=projects
        )
    return FullScan()


def build_lint_run(
    *,
    config: ResolvedConfig,
    selection: ScanSelection,
    json_output: bool,
    changed_lines_only: bool,
) -> LintRun:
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
    deps = build_lint_deps()
    packs = deps.packs
    with measure_phase("config"):
        config = packs.projects.resolve_config()
    run = build_lint_run(
        config=config,
        selection=select_scan(
            config=config,
            deps=deps,
            files=files,
            changed=changed,
            base_ref=base_ref,
        ),
        json_output=json_output,
        changed_lines_only=changed_lines_only,
    )
    result = run_lint_scan(
        run=run,
        deps=deps,
        user_rules=packs.projects.find_user_rules() if personal_rules else None,
    )
    match result:
        case TextLintResult(report=report):
            if report:
                write_output(report.stdout)
                write_to_stream(sys.stderr, report.stderr)
        case FindingsLintResult(step=step):
            # Without --json, only --changed-lines collects findings.
            if not json_output:
                write_findings(list_findings(step))
        case _ as unreachable:
            assert_never(unreachable)
    report_step(command="lint", name="scan", step=result.step, json_output=json_output)
