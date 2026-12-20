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

app = typer.Typer(add_completion=False, rich_markup_mode=None)

Changed = Annotated[
    bool,
    typer.Option("--changed", help="Scan only the files changed against the base ref."),
]
Files = Annotated[
    list[Path] | None,
    typer.Option(
        "--files",
        metavar="FILE",
        help="Scan exactly these files (for pre-commit). One --files per file.",
    ),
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


def looks_like_an_option(token: str) -> bool:
    """Whether a command-line token is an option and never a file path.

    One dash on its own is a file name; anything else that starts with a dash
    is an option.
    """
    return token.startswith("-") and len(token) > 1


def expand_files_option(argv: list[str] | None) -> list[str] | None:
    """Repeat `--files` before each path pre-commit appended to one flag.

    pre-commit runs `rulepack lint --files` and appends the paths to scan to
    it, so `rulepack lint --files a.py b.py` has to keep working. Typer takes
    one path per `--files`, so this rewrites that form to
    `--files a.py --files b.py` (and reads the command line unchanged when
    `argv` is `None`). A path that looks like an option ends the list,
    `--files=path` attaches one path and keeps the list going, and `--files`
    without a path is a usage error, as under argparse.
    """
    if argv is None:
        return None
    expanded: list[str] = []
    collecting = pending = False
    for token in argv:
        if collecting and not looks_like_an_option(token):
            expanded.extend(("--files", token))
            pending = False
            continue
        collecting = False
        name, separator, _value = token.partition("=")
        if name == "--files":
            collecting, pending = True, not separator
            if separator:
                expanded.append(token)
        else:
            expanded.append(token)
    if pending:
        raise typer.BadParameter("--files needs at least one FILE")
    return expanded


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


@app.command()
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
            "--changed can't be combined with --files", param_hint="--files"
        )
    if base_ref is not None and not changed:
        raise typer.BadParameter("--base-ref needs --changed", param_hint="--base-ref")
    # SARIF has no rule notes and reports hint and info both as note.
    if sarif is not None and output != OutputFormat.TEXT:
        raise typer.BadParameter(
            "--sarif can't be combined with --json", param_hint="--sarif"
        )
    user_rules: Path | None = None
    try:
        run = build_run(
            changed=changed,
            files=files,
            base_ref=base_ref,
            output=output,
            sarif_path=sarif,
        )
        if personal_rules:
            user_rules = find_user_rules()
        result = run_lint_scan(run, user_rules=user_rules)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        raise typer.Exit(2) from error
    report_results(command="lint", results={"scan": result}, output=output)
    if not result.ok:
        raise typer.Exit(1)


def main(argv: list[str] | None = None) -> int:
    """`rulepack lint`: scan the repo with its own checks and the selected
    packs' checks. Findings fail lint at every severity."""
    exit_code = 0
    try:
        app(
            args=expand_files_option(argv),
            prog_name="rulepack lint",
            standalone_mode=True,
        )
    except typer.BadParameter as error:
        error.show()
        exit_code = error.exit_code
    except SystemExit as error:
        exit_code = int(error.code or 0)
    return exit_code
