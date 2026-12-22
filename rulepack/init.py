import logging
import os
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, CONFIG_FILE_NAME, resolve_config
from rulepack.utils import write_text_atomically

logger = logging.getLogger(__name__)


def init_project(*, root: Path, local_checks: bool) -> list[Path]:
    """Create missing starter files under `root` without overwriting existing ones."""
    if resolve_config(start=root).file is not None:
        logger.info("init: %s already exists", CONFIG_FILE_NAME)
        return []
    targets: list[tuple[Path, str]] = [
        (
            root / CONFIG_FILE_NAME,
            "# Run rulepack config to see the resolved settings.\n",
        ),
    ]
    if local_checks:
        targets.append((root / CHECKS_DIR_NAME / "rules" / ".gitkeep", ""))
    created: list[Path] = []
    for path, content in targets:
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomically(
            path=path.resolve(),
            text=content.replace("\n", os.linesep),
            creation_mode=0o666,
        )
        created.append(path)
    return created
