from pathlib import Path
from typing import Literal

from pydantic import Field

from rulepack.config import StrictModel
from rulepack.errors import OperationalError

Action = Literal["create", "skip"]


class InitError(OperationalError):
    pass


class PlannedFile(StrictModel):
    path: Path
    action: Action
    content: str = Field(
        default="", description="The full content after the change; empty when skipped."
    )


def plan_new_file(path: Path, content: str) -> PlannedFile:
    if path.exists():
        return PlannedFile(path=path, action="skip")
    return PlannedFile(path=path, action="create", content=content)
