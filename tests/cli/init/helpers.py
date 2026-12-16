import re
from pathlib import Path

from pydantic import BaseModel, Field

PLAN_ROW = re.compile(r"^  (?P<action>\S+(?:,? \S+)?) +(?P<path>\S+)$", re.MULTILINE)


class InitSetup(BaseModel):
    """A repository state and the init options to run in it."""

    arguments: tuple[str, ...] = Field(description="The init options, without --yes.")


class UnconfirmedRun(BaseModel):
    """A way to run init that must leave the repository as it was."""

    flags: tuple[str, ...] = Field(description="Extra init flags.")
    answer: str = Field(description="What the user types at the prompt.")
    exit_code: int


def read_previewed_changes(stderr: str) -> set[str]:
    """The paths that the plan rows of an init preview say will change."""
    return {
        Path(row["path"]).as_posix()
        for row in PLAN_ROW.finditer(stderr)
        if row["action"] != "exists, skipped"
    }


def find_changed_paths(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {path for path in after if before.get(path) != after[path]}
