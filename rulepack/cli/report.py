import logging
from typing import Annotated

import typer

from rulepack.cli.output import write_json_output
from rulepack.lint import OutputFormat, StepResult

logger = logging.getLogger(__name__)

StepJsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]


def log_step_messages(result: StepResult) -> None:
    for message in result.messages:
        logger.error("%s", message)


def report_results(
    *, command: str, results: dict[str, StepResult], output: OutputFormat
) -> None:
    for name, result in results.items():
        if result.skipped:
            logger.info("%s: %s skipped (%s)", command, name, result.skipped)
        elif result.ok:
            logger.info("%s: %s OK", command, name)
        else:
            logger.error("%s: %s FAILED", command, name)
    if output == OutputFormat.TEXT:
        return
    serialized = {name: result.model_dump() for name, result in results.items()}
    write_json_output(serialized)
