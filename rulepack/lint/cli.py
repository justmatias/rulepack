import argparse
import contextlib
import logging
from pathlib import Path

import yaml

from rulepack.config import ConfigError, resolve_config
from rulepack.packs import load_packs
from rulepack.utils import measure_phase

from .changed_files import ChangedFilesError, list_changed_files, read_staged_blobs
from .merged_sgconfig import find_user_rules, open_sgconfig
from .models import LintError, LintRun, OutputFormat
from .report import report
from .selection import matches_scan_config, select_files
from .steps import STEPS, run_step, select_steps

logger = logging.getLogger(__name__)


def build_run(arguments: argparse.Namespace, start: Path | None = None) -> LintRun:
    with measure_phase("config"):
        config = resolve_config(start=start)
    if arguments.files is not None:
        return LintRun(
            config=config,
            files=select_files(config, [Path(name) for name in arguments.files]),
            output=arguments.output,
        )
    if not arguments.changed:
        return LintRun(config=config, output=arguments.output)
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    if arguments.staged:
        staged_blobs = {
            path: object_id
            for path, object_id in read_staged_blobs(config.git_root).items()
            if matches_scan_config(path, config)
        }
        return LintRun(
            config=config,
            files=sorted(staged_blobs),
            staged_blobs=staged_blobs,
            output=arguments.output,
        )
    changed = list_changed_files(
        config.git_root,
        base_ref=arguments.base_ref,
        default_base_ref=config.values.changed.base_ref,
    )
    return LintRun(
        config=config,
        files=select_files(config, changed),
        output=arguments.output,
    )


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack lint",
        description=(
            "Run every check in order: the ast-grep rule tests, the ast-grep scan, "
            "a scan of the invalid fixtures, then the repo's own packs.toml. All "
            "steps run; the exit code is 1 if any failed. Scan findings fail "
            "lint at every severity."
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
        help="With --changed: compare against this ref (default: [changed].base_ref).",
    )
    parser.add_argument(
        "--staged", action="store_true", help="With --changed: only the staged files."
    )
    parser.add_argument("--only", nargs="+", choices=STEPS, metavar="STEP")
    parser.add_argument("--skip", nargs="+", choices=STEPS, metavar="STEP")
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument(
        f"--{OutputFormat.JSON}",
        dest="output",
        action="store_const",
        const=OutputFormat.JSON,
        default=OutputFormat.TEXT,
        help="Print {step: {ok, skipped, findings}} as JSON.",
    )
    formats.add_argument(
        f"--{OutputFormat.JSON_DETAILS}",
        dest="output",
        action="store_const",
        const=OutputFormat.JSON_DETAILS,
        help="Print JSON with scan ranges and bounded rule notes.",
    )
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
    if (arguments.base_ref or arguments.staged) and not arguments.changed:
        parser.error("--base-ref and --staged need --changed")
    if arguments.sarif and "scan" not in select_steps(arguments.only, arguments.skip):
        parser.error("--sarif needs the scan step")
    # SARIF has no rule notes and reports hint and info both as note.
    if arguments.sarif and arguments.output != OutputFormat.TEXT:
        parser.error("--sarif can't be combined with --json or --json-details")
    return arguments


def main(
    argv: list[str] | None = None,
    *,
    start: Path | None = None,
    user_rules: Path | None = None,
) -> int:
    arguments = parse_arguments(argv)
    if arguments.sarif:
        # A run that fails before the scan must not leave an old report to upload.
        arguments.sarif.unlink(missing_ok=True)
    try:
        run = build_run(arguments, start).model_copy(
            update={"sarif_path": arguments.sarif}
        )
        steps = select_steps(arguments.only, arguments.skip)
        with contextlib.ExitStack() as stack:
            if {"test", "scan", "fixtures"} & set(steps):
                with measure_phase("packs"):
                    packs = load_packs(run.config)
                with measure_phase("merged_config"):
                    opened = stack.enter_context(
                        open_sgconfig(
                            config=run.config,
                            packs=packs,
                            include_tests="test" in steps,
                            user_rules=user_rules,
                        )
                    )
                run = run.model_copy(update={"sgconfig": opened.path})
            results = {name: run_step(name, run) for name in steps}
    except (LintError, ConfigError, ChangedFilesError, yaml.YAMLError) as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report(results, run.output)
    return 0 if all(result.ok for result in results.values()) else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main(user_rules=find_user_rules()))
