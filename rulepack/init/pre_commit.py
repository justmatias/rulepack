import re
from pathlib import Path

import yaml

from rulepack.config import StrictModel

from .files import InitError, PlannedFile, read_existing_text, render_template

RULEPACK_REPOSITORY = "https://github.com/justmatias/rulepack"
PRE_COMMIT_CONFIG = ".pre-commit-config.yaml"
# A top-level key, or the `...` that ends the YAML document.
REPOS_END = re.compile(r"^(?:[^\s#-][^:]*:|\.\.\.(?:\s|$))")
LIST_ITEM = re.compile(r"^(?P<indent>\s*)-\s")


class ReposInsertionPoint(StrictModel):
    line_index: int
    item_indent: str


def find_repos_insertion_point(lines: list[str]) -> ReposInsertionPoint:
    """Where the rulepack entry goes in `repos:` and the indent its items use."""
    start = next(
        (index for index, line in enumerate(lines) if re.match(r"^repos:\s*$", line)),
        None,
    )
    if start is None:
        raise InitError(f"{PRE_COMMIT_CONFIG} has no top-level 'repos:' list")
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if REPOS_END.match(lines[index])
        ),
        len(lines),
    )
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    indent = next(
        (
            match["indent"]
            for line in lines[start + 1 : end]
            if (match := LIST_ITEM.match(line))
        ),
        "  ",
    )
    return ReposInsertionPoint(line_index=end, item_indent=indent)


def append_pre_commit_entry(text: str, entry: str) -> str:
    lines = text.splitlines()
    insertion = find_repos_insertion_point(lines)
    end = insertion.line_index
    block = [
        f"{insertion.item_indent}{line}" if line else line
        for line in entry.splitlines()
    ]
    updated = "\n".join([*lines[:end], *block, *lines[end:]]) + "\n"
    try:
        before = yaml.safe_load(text) or {}
    except yaml.YAMLError as error:
        raise InitError(f"{PRE_COMMIT_CONFIG} is not valid YAML: {error}") from error
    expected = {
        **before,
        "repos": [*(before.get("repos") or []), *yaml.safe_load(entry)],
    }
    try:
        after = yaml.safe_load(updated)
    except yaml.YAMLError:
        after = None
    if after != expected:
        raise InitError(f"could not append the rulepack hooks to {PRE_COMMIT_CONFIG}")
    return updated


def plan_pre_commit(root: Path, version: str) -> PlannedFile:
    path = root / PRE_COMMIT_CONFIG
    entry = render_template("pre-commit.yaml", version=version)
    if not path.is_file():
        indented = "".join(f"  {line}\n" for line in entry.splitlines())
        return PlannedFile(path=path, action="create", content=f"repos:\n{indented}")
    text = read_existing_text(path)
    if RULEPACK_REPOSITORY in text:
        return PlannedFile(path=path, action="skip")
    return PlannedFile(
        path=path, action="append", content=append_pre_commit_entry(text, entry)
    )
