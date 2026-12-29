from typing import Literal

from pydantic import Field

from rulepack.core.shared import StrictModel

HookEvent = Literal["post-edit", "stop"]


class HookResult(StrictModel):
    """What the CLI has to print after a hook run, and how to exit."""

    warnings: list[str] = Field(default_factory=list, description="Lines to log.")
    stdout: str = Field(default="", description="Text for stdout, written as is.")
    stderr: str = Field(default="", description="Text for stderr, written as is.")
    exit_code: int = Field(default=0, description="Exit code of the hook command.")
