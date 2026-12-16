import argparse
import importlib
import logging
import sys

import yaml

from rulepack.errors import OperationalError

from .version import PrintVersion

logger = logging.getLogger(__name__)

OPERATIONAL_ERRORS = (OperationalError, yaml.YAMLError, OSError)

COMMANDS = {
    "config": "rulepack.cli.config",
    "hook": "rulepack.cli.hook",
    "init": "rulepack.cli.init",
    "lint": "rulepack.cli.lint",
    "packs": "rulepack.cli.packs",
    "test": "rulepack.cli.test",
    "version": "rulepack.cli.version",
}


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="rulepack",
        description="Run ast-grep checks from shared, versioned rule packs.",
        epilog="Run 'rulepack <command> --help' for what each command does.",
    )
    parser.add_argument(
        "--version",
        action=PrintVersion,
        nargs=0,
        help="show program's version number and exit",
    )
    parser.add_argument("command", choices=COMMANDS)
    parsed = parser.parse_args(arguments[:1])
    command = importlib.import_module(COMMANDS[parsed.command])
    try:
        return int(command.main(argv=arguments[1:]))
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack: %s", error)
        return 2
