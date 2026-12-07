import argparse
import importlib
import logging
import sys

logger = logging.getLogger(__name__)

COMMANDS = {
    "config": "rulepack.config.cli",
    "hook": "rulepack.hook.cli",
    "init": "rulepack.init.cli",
    "lint": "rulepack.lint.cli",
    "packs": "rulepack.packs.cli",
}


class _PrintVersion(argparse.Action):
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        metadata = importlib.import_module("importlib.metadata")
        sys.stdout.write(f"{parser.prog} {metadata.version('rulepack')}\n")
        parser.exit()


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
        action=_PrintVersion,
        nargs=0,
        help="show program's version number and exit",
    )
    parser.add_argument("command", choices=COMMANDS)
    parsed = parser.parse_args(arguments[:1])
    command = importlib.import_module(COMMANDS[parsed.command])
    config = importlib.import_module("rulepack.config")
    try:
        return int(command.main(arguments[1:]))
    except config.ConfigError as error:
        logger.error("rulepack: %s", error)
        return 2
