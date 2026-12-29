from pathlib import Path

from rulepack.config import resolve_config
from rulepack.core.models.config import CHECKS_DIR_NAME, CONFIG_FILE_NAME


def init_project(*, root: Path, local_checks: bool) -> list[Path]:
    """Create missing starter files under `root` without overwriting existing ones.

    Returns the files created, which is none when a config already applies.
    """
    config_path = root / CONFIG_FILE_NAME
    if resolve_config(start=root).file is not None or config_path.exists(
        follow_symlinks=False
    ):
        return []
    targets: list[tuple[Path, str]] = [
        (
            config_path,
            "# Run rulepack config to see the resolved settings.\n",
        ),
    ]
    if local_checks:
        targets.append((root / CHECKS_DIR_NAME / "rules" / ".gitkeep", ""))
    created: list[Path] = []
    for path, content in targets:
        if path.exists(follow_symlinks=False):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            stream.write(content)
        created.append(path)
    return created
