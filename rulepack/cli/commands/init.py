import logging
from pathlib import Path
from typing import Annotated

import typer

from rulepack.config import find_git_root
from rulepack.core.models.config import CHECKS_DIR_NAME, CONFIG_FILE_NAME
from rulepack.init import init_project

logger = logging.getLogger(__name__)

LocalChecks = Annotated[
    bool,
    typer.Option(
        "--local-checks",
        help=(
            f"Create {CHECKS_DIR_NAME}/rules/ for this repo's own checks. "
            "Only used when creating a new config."
        ),
    ),
]


def scaffold(*, local_checks: LocalChecks = False) -> None:
    """Scaffold .rulepack.toml, and with --local-checks an empty lint/rules/ folder."""
    current_directory = Path.cwd().resolve()
    root = find_git_root(current_directory) or current_directory
    created = init_project(root=root, local_checks=local_checks)
    if not created:
        logger.info("init: %s already exists", CONFIG_FILE_NAME)
        logger.info("init: nothing to write")
        return
    for path in created:
        logger.info("init: created %s", path.relative_to(root))
    logger.info("init: done. Run 'rulepack lint' to check your project.")
