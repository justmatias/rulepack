import json
import logging
import sys

from rulepack.engine.outcome import Finding

from .models import OutputFormat, StepResult

logger = logging.getLogger(__name__)


def report(results: dict[str, StepResult], output: OutputFormat) -> None:
    for name, result in results.items():
        if result.skipped:
            logger.info("lint: %s skipped (%s)", name, result.skipped)
        elif result.ok:
            logger.info("lint: %s OK", name)
        else:
            logger.error("lint: %s FAILED", name)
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
