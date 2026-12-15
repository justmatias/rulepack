import json
import logging
import sys

from rulepack.engine import Finding
from rulepack.lint import OutputFormat, StepResult

logger = logging.getLogger(__name__)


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
    hidden_fields = (
        {"findings": {"__all__": set(Finding.DETAIL_FIELDS)}}
        if output == OutputFormat.JSON
        else None
    )
    serialized = {
        name: result.model_dump(exclude=hidden_fields)
        for name, result in results.items()
    }
    sys.stdout.write(json.dumps(serialized, indent=2) + "\n")
