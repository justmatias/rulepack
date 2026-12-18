import argparse
import logging
from pathlib import Path

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.options import add_output_flags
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


def build_run(arguments: argparse.Namespace, start: Path | None = None) -> LintRun:
    with measure_phase("config"):
        config = resolve_config(start=start)
    files = (
        None if arguments.files is None else [Path(name) for name in arguments.files]
    )
    return LintRun(
        config=config,
        selection=select_scan(
            config=config,
            files=files,
            changed=arguments.changed,
            staged=arguments.staged,
            base_ref=arguments.base_ref,
        ),
        output=arguments.output,
        sarif_path=arguments.sarif,
    )


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack lint",
        description=(
            "Scan the repo with its own checks and the selected packs' checks. "
            "Findings fail lint at every severity."
        ),
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--changed",
        action="store_true",
        help="Scan only the files changed against the base ref.",
    )
    selection.add_argument(
        "--files",
        nargs="+",
        metavar="FILE",
        help="Scan exactly these files (for pre-commit).",
    )
    parser.add_argument(
        "--base-ref",
        help=(
            "With --changed: compare against this ref (default: the first of "
            f"{', '.join(DEFAULT_BASE_REFS)} that exists). Not with --staged."
        ),
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="With --changed: only the staged files. Not with --base-ref.",
    )
    parser.add_argument(
        "--personal-rules",
        action="store_true",
        help="Also load personal rules from ~/.config/rulepack/lint/rules/.",
    )
    add_output_flags(parser, OutputFormat.JSON, OutputFormat.JSON_DETAILS)
    parser.add_argument(
        "--sarif",
        type=Path,
        metavar="FILE",
        help=(
            "Write the scan's native SARIF 2.1.0 report to FILE. Any result still "
            "fails lint, at every severity."
        ),
    )
    arguments = parser.parse_args(argv)
    has_base_ref = arguments.base_ref is not None
    if (has_base_ref or arguments.staged) and not arguments.changed:
        parser.error("--base-ref and --staged need --changed")
    if has_base_ref and arguments.staged:
        parser.error(
            "--staged can't be combined with --base-ref: "
            "--staged scans the index, so drop one of them"
        )
    # SARIF has no rule notes and reports hint and info both as note.
    if arguments.sarif and arguments.output != OutputFormat.TEXT:
        parser.error("--sarif can't be combined with --json or --json-details")
    return arguments


def main(
    *,
    argv: list[str] | None = None,
    start: Path | None = None,
    user_rules: Path | None = None,
) -> int:
    arguments = parse_arguments(argv)
    try:
        run = build_run(arguments, start)
        if user_rules is None and arguments.personal_rules:
            user_rules = find_user_rules()
        scan = run_lint_scan(run, user_rules=user_rules)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report_results(command="lint", results={"scan": scan}, output=run.output)
    return 0 if scan.ok else 1
