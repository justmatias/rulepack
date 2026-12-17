import importlib.resources
from pathlib import Path
from typing import Literal

from pydantic import Field

from rulepack.config import StrictModel
from rulepack.errors import OperationalError

Action = Literal["create", "append", "skip"]


class InitError(OperationalError):
    pass


def read_existing_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise InitError(f"{path.name} is not valid UTF-8") from error


class PlannedFile(StrictModel):
    path: Path
    action: Action
    content: str = Field(
        default="", description="The full content after the change; empty when skipped."
    )


def render_template(name: str, **values: str) -> str:
    text = (
        importlib.resources
        .files("rulepack.init")
        .joinpath("templates", name)
        .read_text(encoding="utf-8")
    )
    for key, value in values.items():
        text = text.replace(f"{{{{{key}}}}}", value)
    return text


def plan_new_file(path: Path, content: str) -> PlannedFile:
    if path.exists():
        return PlannedFile(path=path, action="skip")
    return PlannedFile(path=path, action="create", content=content)
