import sys
from pathlib import Path
from typing import ClassVar, Self

from pydantic import Field

from rulepack.hook.events import HookEvent
from rulepack.utils import StrictModel

from .payload import HookPayload


class HookInput(StrictModel):
    directory: Path = Field(description="Resolved working directory.")
    paths: list[Path] = Field(description="Edited paths for this invocation.")
    session_id: str = Field(description="History key, empty for an anonymous scan.")
    continuation: bool = Field(description="Whether a stop already triggered a retry.")


class Harness(StrictModel):
    """Normalize one invocation and deliver its diagnostics."""

    payload: HookPayload = Field(description="Validated input from the agent.")
    report_errors: ClassVar[bool] = True
    exit_code: ClassVar[int] = 2
    event: HookEvent = Field(description="Hook operation requested by the CLI.")

    @classmethod
    def parse(cls, data: object, event: HookEvent) -> Self | None:
        """This harness for the decoded payload, or None when it is another's."""
        payload = HookPayload.model_validate(data)
        return cls(payload=payload, event=event) if cls.matches(payload) else None

    @staticmethod
    def matches(_payload: HookPayload) -> bool:
        return True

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
