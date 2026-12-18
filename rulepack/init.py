import logging
import os
from pathlib import Path
from typing import Literal, Self

from pydantic import Field

from rulepack.config import (
    CHECKS_DIR_NAME,
    CONFIG_FILE_NAME,
    StrictModel,
    resolve_config,
)
from rulepack.utils import write_text_atomically

logger = logging.getLogger(__name__)

Action = Literal["create", "skip"]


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


class InitPlan(StrictModel):
    """Everything init would change, which it previews and then applies."""

    root: Path = Field(description="The repository root init sets up.")
    files: list[PlannedFile] = Field(description="Each file with its planned action.")

    @classmethod
    def build(cls, *, root: Path, local_checks: bool) -> Self:
        """What init would change."""
        config = resolve_config(start=root)
        if config.file is not None:
            logger.info("init: %s already exists", CONFIG_FILE_NAME)
            return cls(root=root, files=[])
        return cls(
            root=root,
            files=cls._plan_layout(root=root, local_checks=local_checks),
        )

    @classmethod
    def _plan_layout(cls, *, root: Path, local_checks: bool) -> list[PlannedFile]:
        """The config, plus a local checks folder when the repo keeps its own checks."""
        config = PlannedFile.for_new_file(
            root / CONFIG_FILE_NAME,
            "# Run rulepack config to see the resolved settings.\n",
        )
        if not local_checks:
            return [config]
        return [
            config,
            PlannedFile.for_new_file(root / CHECKS_DIR_NAME / "rules" / ".gitkeep", ""),
        ]

    @property
    def changes_nothing(self) -> bool:
        return all(planned.action == "skip" for planned in self.files)

    def apply(self) -> None:
        """Write the planned files."""
        for planned in self.files:
            if planned.action == "skip":
                continue
            planned.path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomically(
                path=planned.path.resolve(),
                text=planned.content.replace("\n", os.linesep),
                creation_mode=0o666,
            )
