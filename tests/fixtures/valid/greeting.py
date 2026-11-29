import logging

logger = logging.getLogger(__name__)


def greet(name: str) -> None:
    try:
        logger.info("Hello, %s", name)
    except ValueError:
        logger.exception("Could not greet %s", name)
