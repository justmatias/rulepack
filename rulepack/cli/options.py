import argparse
import re

from rulepack.config import PackReference
from rulepack.lint import OutputFormat
from rulepack.packs import SourceArgument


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
