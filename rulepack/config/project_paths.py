from itertools import chain, takewhile
from pathlib import Path

from rulepack.core.models.config import (
    CHECKS_DIR_NAME,
    CONFIG_FILE_NAME,
    ProjectLocation,
)


def find_git_root(start: Path) -> Path | None:
    """Return the nearest ancestor directory containing `.git`, or None."""
    return next(
        (
            directory
            for directory in (start, *start.parents)
            if (directory / ".git").exists()
        ),
        None,
    )


def locate_project(start: Path) -> ProjectLocation:
    """Find the project that a start folder belongs to, without reading its config."""
    git_root = find_git_root(start)
    config_file = find_config_path(start, git_root)
    return ProjectLocation(
        root=config_file.parent if config_file else (git_root or start),
        config_file=config_file,
        git_root=git_root,
    )


def find_config_path(start: Path, git_root: Path | None) -> Path | None:
    """Find the nearest config without looking above the git root."""
    boundary = git_root or start
    directories = chain((start,), start.parents)
    for directory in takewhile(lambda path: path.is_relative_to(boundary), directories):
        candidate = directory / CONFIG_FILE_NAME
        if candidate.is_file():
            return candidate
    return None


def find_user_rules() -> Path | None:
    """The personal rule folder, if the user has one."""
    directory = Path.home() / ".config" / "rulepack" / CHECKS_DIR_NAME / "rules"
    return directory if directory.is_dir() else None
