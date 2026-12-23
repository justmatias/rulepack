import logging
import sys
from pathlib import Path
from typing import Annotated

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.output import write_output, write_to_stream
from rulepack.cli.report import StepJsonOutput, report_results
from rulepack.config import find_user_rules, resolve_config
from rulepack.lint import (
    DEFAULT_BASE_REFS,
    LintRun,
    OutputFormat,
    run_lint_scan,
    select_scan,
)
from rulepack.utils import measure_phase

logger = logging.getLogger(__name__)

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
PersonalRules = Annotated[
    bool,
    typer.Option(
        "--personal-rules",
        help="Also load personal rules from ~/.config/rulepack/lint/rules/.",
    ),
]


def build_run(
    *,
    changed: bool,
    files: list[Path] | None,
    base_ref: str | None,
    output: OutputFormat,
) -> LintRun:
    """Resolve the config and select the files the arguments ask to scan."""
    with measure_phase("config"):
        config = resolve_config()
    return LintRun(
        config=config,
        selection=select_scan(
            config=config, files=files, changed=changed, base_ref=base_ref
        ),
        output=output,
    )


def scan(
    *,
    changed: Changed = False,
    files: Files = None,
    base_ref: BaseRef = None,
    personal_rules: PersonalRules = False,
    json_output: StepJsonOutput = False,
) -> None:
    """Scan the repo with its own checks and the selected packs' checks.

    Findings fail lint at every severity.
    """
    output = OutputFormat.JSON if json_output else OutputFormat.TEXT
    if changed and files is not None:
        raise typer.BadParameter(
            "--changed can't be combined with file paths", param_hint="--changed"
        )
    if base_ref is not None and not changed:
        raise typer.BadParameter("--base-ref needs --changed", param_hint="--base-ref")
    try:
        run = build_run(
            changed=changed,
            files=files,
            base_ref=base_ref,
            output=output,
        )
        user_rules = find_user_rules() if personal_rules else None
        result = run_lint_scan(run, user_rules=user_rules)
        if result.report:
            write_output(result.report.stdout)
            write_to_stream(sys.stderr, result.report.stderr)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        raise typer.Exit(2) from error
    report_results(command="lint", results={"scan": result.step}, output=output)
    if not result.step.ok:
        raise typer.Exit(1)
