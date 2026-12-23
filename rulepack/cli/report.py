import json
import logging
import sys
from typing import Annotated

import typer

from rulepack.lint import OutputFormat, StepResult

logger = logging.getLogger(__name__)

JsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]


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
    sys.stdout.write(json.dumps(serialized, separators=(",", ":")) + "\n")
