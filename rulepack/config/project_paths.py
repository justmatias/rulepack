from itertools import chain, takewhile
from pathlib import Path
from typing import Self

from pydantic import Field

from rulepack.core.shared import StrictModel
from rulepack.utils import find_git_root

CONFIG_FILE_NAME = ".rulepack.toml"
CHECKS_DIR_NAME = "lint"


class ProjectLocation(StrictModel):
    root: Path = Field(description="Folder of the config, else Git root or start.")
    config_file: Path | None = Field(description="Nearest config inside the Git root.")
    git_root: Path | None = Field(description="Git root above the start folder.")

    @classmethod
    def locate(cls, start: Path) -> Self:
        """Find the project that a start folder belongs to, without reading its config."""
        git_root = find_git_root(start)
        config_file = find_config_path(start, git_root)
        return cls(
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
