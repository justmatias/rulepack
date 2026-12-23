import json
import sys
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, StrictBool

from rulepack.hook.harnesses.harness import Harness
from rulepack.hook.harnesses.payload import HookPayload
from rulepack.hook.harnesses.setup import ANTIGRAVITY_SETUP

EVENT_NAME_KEY = "hookEventName"


class ToolCall(BaseModel):
    name: str
    args: dict[str, object]


class AntigravityEvent(BaseModel):
    name: str = Field(alias=EVENT_NAME_KEY)
    conversation: str = Field(default="", alias="conversationId")
    cwd: Path | None = None
    workspaces: list[Path] = Field(default_factory=list, alias="workspacePaths")
    tool: ToolCall | None = Field(default=None, alias="toolCall")
    continuation: StrictBool = Field(default=False, alias="continuationActive")
    error: str = ""
    result: str | None = None

    @property
    def edited_path(self) -> Path | None:
        if self.error or self.result is None or self.tool is None:
            return None
        if self.tool.name not in ANTIGRAVITY_SETUP.edit_tools:
            return None
        path = self.tool.args.get("Path")
        return Path(path) if isinstance(path, str) and path.strip() else None


class Antigravity(Harness):
    report_errors = False
    result: str | None = Field(description="Original tool output, absent for Stop.")

    @classmethod
    def parse(cls, data: object, event: str) -> Self | None:
        if not isinstance(data, dict) or EVENT_NAME_KEY not in data:
            return None
        request = AntigravityEvent.model_validate(data)
        editing = event == "post-edit"
        hook_event = "post-edit" if editing else "stop"
        if request.name != ANTIGRAVITY_SETUP.events[hook_event]:
            raise ValueError("Unexpected Antigravity hook event")
        directory = request.cwd
        path = request.edited_path if editing else None
        if directory is None:
            directory = next(
                (
                    root
                    for root in request.workspaces
                    if path and path.is_relative_to(root)
                ),
                None,
            )
            if directory is None and request.workspaces:
                directory = request.workspaces[0]
        if directory is None:
            raise ValueError("Missing Antigravity workspace")
        return cls(
            payload=HookPayload(
                cwd=directory,
                file_path=path,
                session_id=request.conversation,
                stop_hook_active=request.continuation,
            ),
            event=event,
            result=request.result if editing else None,
        )

    def write(self, text: str) -> int:
        response = (
            {"decision": "continue", "reason": text}
            if self.result is None
            else {"overwriteResult": f"{self.result}\n\n{text}"}
        )
        sys.stdout.write(json.dumps(response) + "\n")
        return 0
