import re
from pathlib import Path

from pydantic import BaseModel, Field

PLAN_ROW = re.compile(r"^  (?P<action>\S+(?:,? \S+)?) +(?P<path>\S+)$", re.MULTILINE)


class UnconfirmedRun(BaseModel):
    """A way to run init that must leave the repository as it was."""

    flags: tuple[str, ...] = Field(description="Extra init flags.")
    answer: str = Field(description="What the user types at the prompt.")
    exit_code: int = Field(description="The exit code init returns.")


def read_previewed_changes(stderr: str) -> set[str]:
    """The paths that the plan rows of an init preview say will change."""
    return {
        Path(row["path"]).as_posix()
        for row in PLAN_ROW.finditer(stderr)
        if row["action"] != "exists, skipped"
    }


def find_changed_paths(before: dict[str, str], after: dict[str, str]) -> set[str]:
    """The paths created, changed or deleted between two snapshots."""
    return {
        path
        for path in before.keys() | after.keys()
        if before.get(path) != after.get(path)
    }


def read_tree(repository: Path) -> dict[str, str]:
    return {
        path.relative_to(repository).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(repository.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(repository).parts
    }
