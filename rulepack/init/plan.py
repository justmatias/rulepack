import importlib.metadata
import importlib.resources
import logging
import os
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import tomlkit
import yaml
from pydantic import Field

from rulepack.config import (
    CONFIG_FILE_NAME,
    ConfigError,
    GitSource,
    PackReference,
    ResolvedConfig,
    StrictModel,
    resolve_config,
)
from rulepack.errors import OperationalError
from rulepack.packs import (
    SourceArgument,
    add_packs,
    configure_sources,
    group_selected_packs,
    lock_project_sources,
)
from rulepack.utils import write_text_atomically

logger = logging.getLogger(__name__)

Action = Literal["create", "append", "skip"]
RULEPACK_REPOSITORY = "https://github.com/justmatias/rulepack"
PRE_COMMIT_CONFIG = ".pre-commit-config.yaml"
WORKFLOW = Path(".github/workflows/rulepack.yml")
PYPROJECT = "pyproject.toml"
POE_TASKS_FILE = "poe_tasks.toml"
POE_TASK_HEADER = re.compile(r"^\[[^\]]*\.(?P<task>[A-Za-z0-9_-]+)\]$", re.MULTILINE)
# A top-level key, or the `...` that ends the YAML document.
REPOS_END = re.compile(r"^(?:[^\s#-][^:]*:|\.\.\.(?:\s|$))")
LIST_ITEM = re.compile(r"^(?P<indent>\s*)-\s")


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


class InitOptions(StrictModel):
    sources: list[SourceArgument] = Field(description="The --source arguments.")
    packs: list[PackReference] = Field(description="The --pack arguments.")
    pre_commit: bool = Field(description="Add the rulepack pre-commit hooks.")
    ci: Literal["github"] | None = Field(description="The CI workflow to write.")
    poe: bool = Field(description="Add the rulepack poe tasks.")


class PoeTasksTarget(StrictModel):
    path: Path
    table: str = Field(description="The dotted table the tasks live under.")


class ReposInsertionPoint(StrictModel):
    line_index: int
    item_indent: str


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


def render_sources(sources: list[SourceArgument]) -> str:
    """An empty `packs` selection and a `[sources]` table per source."""
    if not sources:
        return ""
    source_tables = {
        source.name: source.model_dump(exclude={"name"}) for source in sources
    }
    return (
        '# Select packs as "<source>/<pack>", or all of a source as "<source>/*";\n'
        "# `rulepack packs list` shows them.\n"
        + tomlkit.dumps({"packs": [], "sources": source_tables})
        + "\n"
    )


def plan_layout(
    *, root: Path, checks_dir: str | None, sources: list[SourceArgument]
) -> list[PlannedFile]:
    """The config, plus a local checks folder when the repo keeps its own checks."""
    local_checks = (
        tomlkit.dumps({"checks_dir": checks_dir}) + "\n" if checks_dir else ""
    )
    config = plan_new_file(
        root / CONFIG_FILE_NAME,
        render_template(
            "rulepack.toml",
            sources=render_sources(sources),
            local_checks=local_checks,
        ),
    )
    if checks_dir is None:
        return [config]
    checks = root / checks_dir
    return [
        config,
        plan_new_file(checks / "rules" / ".gitkeep", ""),
        plan_new_file(checks / "rule-tests" / ".gitkeep", ""),
    ]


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


def plan_workflow(root: Path, version: str) -> PlannedFile:
    return plan_new_file(
        root / WORKFLOW, render_template("workflow.yml", version=version)
    )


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


def validate_requested_sources(config: ResolvedConfig, options: InitOptions) -> None:
    """Name a local input error before init writes anything, in a dry run too."""
    if options.packs:
        # `add_packs` saves a new --source only after its fetch, so a retry must
        # still accept one; only a conflict or an undeclared source fails here.
        try:
            selected = configure_sources(config, options.sources)
            selected.values.packs = [*config.values.packs, *options.packs]
            group_selected_packs(selected)
        except ConfigError as error:
            raise InitError(str(error)) from error
        return
    if config.file is None:
        return
    for source in options.sources:
        if config.values.sources.get(source.name) != GitSource(
            git=source.git, ref=source.ref
        ):
            raise InitError(
                f"--source {source.name!r} does not match the existing layout. "
                f"Declare the source in {CONFIG_FILE_NAME} and run 'rulepack packs lock'."
            )


class InitPlan(StrictModel):
    """Everything init would change, which it previews and then applies."""

    root: Path = Field(description="The repository root init sets up.")
    files: list[PlannedFile] = Field(description="Each file with its planned action.")
    packs: list[PackReference] = Field(
        description="Packs to add to the selection and lock."
    )
    sources: list[SourceArgument] = Field(description="Sources to declare and lock.")

    @property
    def locks_sources(self) -> bool:
        return bool(self.packs or self.sources)

    @property
    def changes_nothing(self) -> bool:
        return not self.locks_sources and all(
            planned.action == "skip" for planned in self.files
        )

    def apply(self) -> None:
        """Write the planned files, then select the packs and lock the sources."""
        self._write_files()
        self._lock_sources()

    def _write_files(self) -> None:
        for planned in self.files:
            if planned.action == "skip":
                continue
            planned.path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomically(
                path=planned.path.resolve(),
                text=planned.content.replace("\n", os.linesep),
                creation_mode=0o666,
            )

    def _lock_sources(self) -> None:
        if self.packs:
            add_packs(
                config=resolve_config(start=self.root),
                references=self.packs,
                arguments=self.sources,
            )
        elif self.sources:
            # Keep pins already in rulepack.lock so a rerun after a failed fetch
            # finishes the lock instead of skipping it.
            logger.info("init: locking the sources in rulepack.lock")
            config = resolve_config(start=self.root)
            lock = lock_project_sources(config=config)
            logger.info(
                "packs: locked %d source(s) in %s", len(lock.sources), config.lock_file
            )


def build_plan(
    *, root: Path, options: InitOptions, choose_checks_dir: Callable[[], str | None]
) -> InitPlan:
    """What init would change; `choose_checks_dir` runs only for a new layout."""
    files: list[PlannedFile] = []
    config = resolve_config(start=root)
    validate_requested_sources(config, options)
    if config.file is not None:
        logger.info("init: %s already exists", CONFIG_FILE_NAME)
    else:
        sources = [] if options.packs else options.sources
        files.extend(
            plan_layout(root=root, checks_dir=choose_checks_dir(), sources=sources)
        )
    version = importlib.metadata.version("rulepack")
    if options.pre_commit:
        files.append(plan_pre_commit(root, version))
    if options.ci == "github":
        files.append(plan_workflow(root, version))
    if options.poe:
        files.append(plan_poe_tasks(root))
    return InitPlan(
        root=root, files=files, packs=options.packs, sources=options.sources
    )
