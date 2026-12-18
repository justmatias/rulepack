import argparse
import importlib
import logging
import sys

from .errors import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

COMMANDS = {
    "config": "rulepack.cli.commands.config",
    "hook": "rulepack.cli.commands.hook",
    "init": "rulepack.cli.commands.init",
    "lint": "rulepack.cli.commands.lint",
    "packs": "rulepack.cli.commands.packs",
    "version": "rulepack.cli.commands.version",
}


class PrintVersion(argparse.Action):
    # argparse calls an action with positional arguments.
    # ast-grep-ignore: review-keyword-only-parameters
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        # Commands load lazily, only from the modules COMMANDS lists.
        # ast-grep-ignore: no-dynamic-internal-imports
        version = importlib.import_module(COMMANDS["version"])
        parser.exit(version.main(argv=[]))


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
    # Commands load lazily, only from the modules COMMANDS lists.
    # ast-grep-ignore: no-dynamic-internal-imports
    command = importlib.import_module(COMMANDS[parsed.command])
    try:
        return int(command.main(argv=arguments[1:]))
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack: %s", error)
        return 2
