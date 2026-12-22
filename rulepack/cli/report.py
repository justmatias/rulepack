import json
import logging
import sys

from rulepack.lint import StepResult

logger = logging.getLogger(__name__)


def report_results(
    *, command: str, results: dict[str, StepResult], json_output: bool
) -> None:
    for name, result in results.items():
        if result.skipped:
            logger.info("%s: %s skipped (%s)", command, name, result.skipped)
        elif result.ok:
            logger.info("%s: %s OK", command, name)
        else:
            logger.error("%s: %s FAILED", command, name)
    if not json_output:
        return
    serialized = {name: result.model_dump() for name, result in results.items()}
    sys.stdout.write(json.dumps(serialized, indent=2) + "\n")
