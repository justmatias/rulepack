import logging
from pathlib import Path
from typing import Annotated

import typer

from rulepack.core.models.config import CHECKS_DIR_NAME, CONFIG_FILE_NAME
from rulepack.core.ports import ProjectStore
from rulepack.injections import build_container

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
    projects = build_container().get(ProjectStore)
    root = projects.locate(current_directory).git_root or current_directory
    created = projects.init_project(root=root, local_checks=local_checks)
    if not created:
        logger.info("init: %s already exists", CONFIG_FILE_NAME)
        logger.info("init: nothing to write")
        return
    for path in created:
        logger.info("init: created %s", path.relative_to(root))
    logger.info("init: done. Run 'rulepack lint' to check your project.")
