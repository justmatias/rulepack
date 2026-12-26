from pathlib import Path
from typing import Annotated

import typer

from rulepack.cli.lint import LintOptions, run_lint
from rulepack.cli.options import StepJsonOutput
from rulepack.lint import DEFAULT_BASE_REFS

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
    options = LintOptions(
        changed=changed,
        files=files,
        base_ref=base_ref,
        changed_lines_only=changed_lines_only,
        personal_rules=personal_rules,
        json_output=json_output,
    )
    if problem := options.find_usage_error():
        raise typer.BadParameter(problem.message, param_hint=problem.option)
    if exit_code := run_lint(options):
        raise typer.Exit(exit_code)
