import sys
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, Field

from .payload import HookPayload


class HookInput(BaseModel):
    directory: Path = Field(description="Resolved working directory.")
    paths: list[Path] = Field(description="Edited paths for this invocation.")
    session_id: str = Field(description="History key, empty for an anonymous scan.")
    continuation: bool = Field(description="Whether a stop already triggered a retry.")


class Harness(BaseModel):
    """Normalize one invocation and deliver its diagnostics."""

    payload: HookPayload = Field(description="Validated input from the agent.")
    exit_code: ClassVar[int] = 2
    event: str = Field(description="Hook operation requested by the CLI.")

    def normalize(self) -> HookInput:
        directory = self.payload.resolve_directory()
        return HookInput(
            directory=directory,
            paths=self.payload.list_edited_paths(directory)
            if self.event == "post-edit"
            else [],
            session_id=self.payload.session_id,
            continuation=self.payload.is_stop_continuation(),
        )

    def write(self, text: str) -> int:
        sys.stderr.write(text + "\n")
        return self.exit_code
