import importlib.metadata
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import tomlkit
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
from rulepack.packs import (
    SourceArgument,
    add_packs,
    configure_sources,
    group_selected_packs,
    lock_project_sources,
)
from rulepack.utils import write_text_atomically

from .files import InitError, PlannedFile, plan_new_file, render_template
from .poe import plan_poe_tasks
from .pre_commit import plan_pre_commit

logger = logging.getLogger(__name__)

WORKFLOW = Path(".github/workflows/rulepack.yml")


class InitOptions(StrictModel):
    sources: list[SourceArgument] = Field(description="The --source arguments.")
    packs: list[PackReference] = Field(description="The --pack arguments.")
    pre_commit: bool = Field(description="Add the rulepack pre-commit hooks.")
    ci: Literal["github"] | None = Field(description="The CI workflow to write.")
    poe: bool = Field(description="Add the rulepack poe tasks.")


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


def plan_workflow(root: Path, version: str) -> PlannedFile:
    return plan_new_file(
        root / WORKFLOW, render_template("workflow.yml", version=version)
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
