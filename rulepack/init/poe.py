import re
import tomllib
from pathlib import Path

from pydantic import Field

from rulepack.config import StrictModel

from .files import InitError, PlannedFile, read_existing_text, render_template

PYPROJECT = "pyproject.toml"
POE_TASKS_FILE = "poe_tasks.toml"
POE_TASK_HEADER = re.compile(r"^\[[^\]]*\.(?P<task>[A-Za-z0-9_-]+)\]$", re.MULTILINE)


class PoeTasksTarget(StrictModel):
    path: Path
    table: str = Field(description="The dotted table the tasks live under.")


def choose_poe_tasks_target(root: Path) -> PoeTasksTarget:
    """pyproject.toml when the repo has one; otherwise poe's own poe_tasks.toml."""
    pyproject = root / PYPROJECT
    if pyproject.is_file():
        return PoeTasksTarget(path=pyproject, table="tool.poe.tasks")
    return PoeTasksTarget(path=root / POE_TASKS_FILE, table="tasks")


def read_poe_task_names(text: str, target: PoeTasksTarget) -> set[str]:
    try:
        table = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise InitError(f"{target.path.name} is not valid TOML: {error}") from error
    for key in target.table.split("."):
        table = table.get(key) or {}
    return set(table)


def split_poe_task_blocks(table: str) -> dict[str, str]:
    """The template's blocks (separated by blank lines), by the task they define."""
    blocks = render_template("poe-tasks.toml", table=table).strip().split("\n\n")
    return {
        match["task"]: block
        for block in blocks
        if (match := POE_TASK_HEADER.search(block))
    }


def plan_poe_tasks(root: Path) -> PlannedFile:
    target = choose_poe_tasks_target(root)
    path = target.path
    text = read_existing_text(path) if path.is_file() else ""
    defined = read_poe_task_names(text, target)
    blocks = split_poe_task_blocks(target.table)
    missing = [block for task, block in blocks.items() if task not in defined]
    if not missing:
        return PlannedFile(path=path, action="skip")
    separator = "\n" if text and not text.endswith("\n") else ""
    prefix = f"{text}{separator}\n" if text else ""
    updated = prefix + "\n\n".join(missing) + "\n"
    # Appended tables clash with tasks the file defines inline (`tasks = {...}`).
    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as error:
        raise InitError(f"could not add the poe tasks to {path.name}") from error
    return PlannedFile(
        path=path, action="append" if text else "create", content=updated
    )
