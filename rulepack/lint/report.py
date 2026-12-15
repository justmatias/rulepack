import argparse
import json
import logging
import sys

from rulepack.engine import Finding

from .models import OutputFormat, StepResult

logger = logging.getLogger(__name__)

OUTPUT_FORMAT_HELP = {
    OutputFormat.JSON: "Print {step: {ok, skipped, findings}} as JSON.",
    OutputFormat.JSON_DETAILS: "Print JSON with scan ranges and bounded rule notes.",
}


def add_output_flags(
    parser: argparse.ArgumentParser, *output_formats: OutputFormat
) -> None:
    """Add one mutually exclusive flag per format; without one, output is text."""
    flags = parser.add_mutually_exclusive_group()
    for output_format in output_formats:
        flags.add_argument(
            f"--{output_format}",
            dest="output",
            action="store_const",
            const=output_format,
            help=OUTPUT_FORMAT_HELP[output_format],
        )
    parser.set_defaults(output=OutputFormat.TEXT)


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
