import logging

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.report import StepJsonOutput, report_results
from rulepack.config import resolve_config
from rulepack.lint import OutputFormat
from rulepack.verify import run_local_rule_tests

logger = logging.getLogger(__name__)


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    output = OutputFormat.JSON if json_output else OutputFormat.TEXT
    try:
        config = resolve_config()
        result = run_local_rule_tests(config)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack test: %s", error)
        raise typer.Exit(2) from error
    for message in result.messages:
        logger.error("%s", message)
    report_results(command="test", results={"rule-tests": result}, output=output)
    if not result.ok:
        raise typer.Exit(1)
