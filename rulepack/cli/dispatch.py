import logging

from rulepack.errors import OPERATIONAL_ERRORS

from .fast_path import parse, run_like_typer

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        command = parse(argv)
        if command is not None:
            return run_like_typer(command)
        # Typer is slow to import, so only the commands that need it pay for it.
        from .application import run_app  # pylint: disable=import-outside-toplevel

        return run_app(argv)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack: %s", error)
        return 2
