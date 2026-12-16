import argparse
import logging
import sys
from pathlib import Path

from rulepack.config import resolve_config
from rulepack.hook import HookScan, normalize_file_key
from rulepack.lint import (
    LintError,
    LintRun,
    OutputFormat,
    list_changed_files,
    matches_scan_config,
    read_staged_blobs,
    run_lint_scan,
    select_files,
    validate_sarif_destination,
)
from rulepack.rules import find_user_rules
from rulepack.utils import measure_phase

from .dispatcher import OPERATIONAL_ERRORS
from .options import add_output_flags
from .report import report_results

logger = logging.getLogger(__name__)


def build_run(arguments: argparse.Namespace, start: Path | None = None) -> LintRun:
    with measure_phase("config"):
        config = resolve_config(start=start)
    if arguments.files is not None:
        return LintRun(
            config=config,
            files=select_files(config, [Path(name) for name in arguments.files]),
            output=arguments.output,
            sarif_path=arguments.sarif,
        )
    if not arguments.changed:
        return LintRun(
            config=config,
            output=arguments.output,
            sarif_path=arguments.sarif,
        )
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    if arguments.staged:
        staged_blobs = {
            path: object_id
            for path, object_id in read_staged_blobs(config.root).items()
            if matches_scan_config(path, config)
        }
        return LintRun(
            config=config,
            files=sorted(staged_blobs),
            staged_blobs=staged_blobs,
            output=arguments.output,
            sarif_path=arguments.sarif,
        )
    changed = list_changed_files(
        root=config.root,
        base_ref=arguments.base_ref,
        default_base_ref=config.values.changed.base_ref,
    )
    return LintRun(
        config=config,
        files=select_files(config, changed),
        output=arguments.output,
        sarif_path=arguments.sarif,
    )


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack lint",
        description=(
            "Scan the repo with its own checks and the selected packs' checks. "
            "Findings fail lint at every severity. Run 'rulepack test' to test "
            "the checks themselves."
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
            "With --changed: compare against this ref (default: [changed].base_ref). "
            "Not with --staged."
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
    if __name__ == "__main__":
        parser.add_argument("--hook-scan", action="store_true", help=argparse.SUPPRESS)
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
        if run.sarif_path is not None:
            validate_sarif_destination(
                destination=run.sarif_path, run=run, user_rules=user_rules
            )
            # A scan that fails must not leave an old report to upload.
            try:
                run.sarif_path.unlink(missing_ok=True)
            except OSError as error:
                raise LintError(
                    f"cannot remove SARIF destination '{run.sarif_path}': {error}"
                ) from error
        scan = run_lint_scan(run, user_rules=user_rules)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        return 2
    if __name__ == "__main__" and arguments.hook_scan:
        files = {
            normalize_file_key(path, root=run.config.root) for path in run.files or []
        }
        result = HookScan(files=files, **scan.model_dump())
        sys.stdout.buffer.write(result.model_dump_json().encode())
        return 0
    report_results(command="lint", results={"scan": scan}, output=run.output)
    return 0 if scan.ok else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main(user_rules=find_user_rules()))
