import argparse

from rulepack.lint import OutputFormat


def add_output_flags(parser: argparse.ArgumentParser) -> None:
    """Add `--json`; without it, output is text."""
    parser.add_argument(
        "--json",
        dest="output",
        action="store_const",
        const=OutputFormat.JSON,
        default=OutputFormat.TEXT,
        help="Print {step: {ok, skipped, findings}} as JSON.",
    )
