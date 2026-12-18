from itertools import chain, takewhile
from pathlib import Path

CONFIG_FILE_NAME = ".rulepack.toml"
# The repo's own checks: `rules/`, `rule-tests/` and an optional `sgconfig.yml`.
CHECKS_DIR_NAME = "lint"


def find_git_root(start: Path) -> Path | None:
    return next(
        (
            directory
            for directory in (start, *start.parents)
            if (directory / ".git").exists()
        ),
        None,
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
    directory = Path.home() / ".config" / "rulepack" / "lint" / "rules"
    return directory if directory.is_dir() else None
