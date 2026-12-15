import argparse
import contextlib
import logging
from pathlib import Path

import yaml

from rulepack.config import ConfigError, resolve_config
from rulepack.lint import (
    LintError,
    LintRun,
    OutputFormat,
    open_lint_sgconfig,
    report_results,
    run_step,
)
from rulepack.utils import measure_phase
from rulepack.verify import TEST_STEPS, VERIFY_STEPS, select_test_steps

from .options import add_output_flags

logger = logging.getLogger(__name__)


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack test",
        description=(
            "Test the checks in order: the ast-grep rule tests, a scan of the "
            "invalid fixtures, then the repo's own packs.toml. All steps run; the "
            "exit code is 1 if any failed."
        ),
    )
    parser.add_argument("--only", nargs="+", choices=TEST_STEPS, metavar="STEP")
    parser.add_argument("--skip", nargs="+", choices=TEST_STEPS, metavar="STEP")
    add_output_flags(parser, OutputFormat.JSON)
    return parser.parse_args(argv)


# rulepack.cli calls every command's main with argv as its first argument.
def main(argv: list[str] | None = None, *, start: Path | None = None) -> int:
    arguments = parse_arguments(argv)
    steps = select_test_steps(arguments.only, arguments.skip)
    try:
        with measure_phase("config"):
            config = resolve_config(start=start)
        run = LintRun(config=config, output=arguments.output)
        with contextlib.ExitStack() as stack:
            if {"rules", "fixtures"} & set(steps):
                opened = stack.enter_context(
                    open_lint_sgconfig(config=config, include_tests="rules" in steps)
                )
                run = run.model_copy(update={"sgconfig": opened.path})
            results = {
                name: run_step(
                    command="test", name=name, run=run, action=VERIFY_STEPS[name]
                )
                for name in steps
            }
    except (LintError, ConfigError, yaml.YAMLError) as error:
        logger.error("rulepack test: %s", error)
        return 2
    report_results(command="test", results=results, output=run.output)
    return 0 if all(result.ok for result in results.values()) else 1
