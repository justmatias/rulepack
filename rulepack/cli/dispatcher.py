import argparse
import logging
import sys
from importlib import metadata

from .commands import config, hook, init, lint, packs
from .errors import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

COMMANDS = {
    "config": config,
    "hook": hook,
    "init": init,
    "lint": lint,
    "packs": packs,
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
        action="version",
        version=f"rulepack {metadata.version('rulepack')}",
    )
    parser.add_argument("command", choices=COMMANDS)
    parsed = parser.parse_args(arguments[:1])
    command = COMMANDS[parsed.command]
    try:
        return int(command.main(argv=arguments[1:]))
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack: %s", error)
        return 2
