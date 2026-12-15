import argparse
import logging
from pathlib import Path

import yaml

from rulepack.config import ConfigError
from rulepack.lint import LintError, OutputFormat
from rulepack.verify import TEST_STEPS, verify_project

from .options import add_output_flags
from .report import report_results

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
    try:
        results = verify_project(
            only=arguments.only,
            skip=arguments.skip,
            output=arguments.output,
            start=start,
        )
    except (LintError, ConfigError, yaml.YAMLError) as error:
        logger.error("rulepack test: %s", error)
        return 2
    report_results(command="test", results=results, output=arguments.output)
    return 0 if all(result.ok for result in results.values()) else 1
