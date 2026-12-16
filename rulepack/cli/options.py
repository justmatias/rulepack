import argparse
import re

import yaml

from rulepack.config import PackReference
from rulepack.engine import SarifWriteError, ToolLaunchError
from rulepack.errors import OperationalError
from rulepack.lint import OutputFormat
from rulepack.packs import SourceArgument

OPERATIONAL_ERRORS: tuple[type[Exception], ...] = (
    OperationalError,
    ToolLaunchError,
    SarifWriteError,
    yaml.YAMLError,
)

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


def parse_source_argument(value: str) -> SourceArgument:
    name, separator, location = value.partition("=")
    git, ref_separator, ref = location.rpartition("@")
    if not (separator and ref_separator and git and ref) or not re.fullmatch(
        r"[A-Za-z0-9_-]+", name
    ):
        raise argparse.ArgumentTypeError(
            f"'{value}' must look like <name>=<git url>@<ref>, "
            "with a name of letters, digits, '-' or '_'"
        )
    return SourceArgument(name=name, git=git, ref=ref)


def parse_pack_argument(value: str) -> PackReference:
    try:
        return PackReference.parse(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def add_source_option(parser: argparse.ArgumentParser, help_text: str) -> None:
    parser.add_argument(
        "--source",
        type=parse_source_argument,
        action="append",
        default=[],
        metavar="NAME=URL@REF",
        help=help_text,
    )
