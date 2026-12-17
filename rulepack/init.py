import logging
import os
from pathlib import Path
from typing import Literal, Self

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

Action = Literal["create", "skip"]


class InitError(OperationalError):
    pass


class PlannedFile(StrictModel):
    path: Path
    action: Action
    content: str = Field(
        default="", description="The full content after the change; empty when skipped."
    )

    @classmethod
    def for_new_file(cls, path: Path, content: str) -> Self:
        if path.exists():
            return cls(path=path, action="skip")
        return cls(path=path, action="create", content=content)


class InitOptions(StrictModel):
    sources: list[SourceArgument] = Field(description="The --source arguments.")
    packs: list[PackReference] = Field(description="The --pack arguments.")
    checks_dir: str | None = Field(description="Local checks folder to scaffold.")


class InitPlan(StrictModel):
    """Everything init would change, which it previews and then applies."""

    root: Path = Field(description="The repository root init sets up.")
    files: list[PlannedFile] = Field(description="Each file with its planned action.")
    packs: list[PackReference] = Field(
        description="Packs to add to the selection and lock."
    )
    sources: list[SourceArgument] = Field(description="Sources to declare and lock.")

    @classmethod
    def build(cls, *, root: Path, options: InitOptions) -> Self:
        """What init would change."""
        files: list[PlannedFile] = []
        config = resolve_config(start=root)
        cls._validate_requested_sources(config, options)
        if config.file is not None:
            logger.info("init: %s already exists", CONFIG_FILE_NAME)
        else:
            sources = [] if options.packs else options.sources
            files = cls._plan_layout(
                root=root, checks_dir=options.checks_dir, sources=sources
            )
        return cls(
            root=root, files=files, packs=options.packs, sources=options.sources
        )

    @staticmethod
    def _render_sources(sources: list[SourceArgument]) -> str:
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
        )

    @classmethod
    def _plan_layout(
        cls,
        *,
        root: Path,
        checks_dir: str | None,
        sources: list[SourceArgument],
    ) -> list[PlannedFile]:
        """The config, plus a local checks folder when the repo keeps its own checks."""
        local_checks = tomlkit.dumps({"checks_dir": checks_dir}) if checks_dir else ""
        config = PlannedFile.for_new_file(
            root / CONFIG_FILE_NAME,
            "# Run rulepack config to see the resolved settings.\n"
            + local_checks
            + cls._render_sources(sources),
        )
        if checks_dir is None:
            return [config]
        checks = root / checks_dir
        return [
            config,
            PlannedFile.for_new_file(checks / "rules" / ".gitkeep", ""),
        ]

    @staticmethod
    def _validate_requested_sources(
        config: ResolvedConfig, options: InitOptions
    ) -> None:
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
