import logging
from pathlib import Path
from typing import Annotated

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.report import report_results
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
JsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]
SarifPath = Annotated[
    Path | None,
    typer.Option(
        "--sarif",
        metavar="FILE",
        help=(
            "Write the scan's native SARIF 2.1.0 report to FILE. Any result still "
            "fails lint, at every severity."
        ),
    ),
]


def build_run(
    *,
    changed: bool,
    files: list[Path] | None,
    base_ref: str | None,
    output: OutputFormat,
    sarif_path: Path | None,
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
        sarif_path=sarif_path,
    )


def scan(  # pylint: disable=too-many-arguments  # one Typer parameter per lint flag
    *,
    changed: Changed = False,
    files: Files = None,
    base_ref: BaseRef = None,
    personal_rules: PersonalRules = False,
    json_output: JsonOutput = False,
    sarif: SarifPath = None,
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
    # SARIF has no rule notes and reports hint and info both as note.
    if sarif is not None and output != OutputFormat.TEXT:
        raise typer.BadParameter(
            "--sarif can't be combined with --json", param_hint="--sarif"
        )
    try:
        run = build_run(
            changed=changed,
            files=files,
            base_ref=base_ref,
            output=output,
            sarif_path=sarif,
        )
        user_rules = find_user_rules() if personal_rules else None
        result = run_lint_scan(run, user_rules=user_rules)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        raise typer.Exit(2) from error
    report_results(command="lint", results={"scan": result}, output=output)
    if not result.ok:
        raise typer.Exit(1)
