import json
from pathlib import Path
from typing import ClassVar, Self

from pydantic import BaseModel, Field, StrictBool

from rulepack.hook.events import HookEvent, HookResult
from rulepack.utils import StrictModel

from .payload import HookPayload
from .setup import ANTIGRAVITY_SETUP, CURSOR_SETUP

EVENT_NAME_KEY = "hookEventName"


class SessionInput(StrictModel):
    """What every hook event's input carries."""

    directory: Path = Field(description="Resolved working directory.")
    session_id: str = Field(description="History key, empty for an anonymous scan.")


class PostEditInput(SessionInput):
    paths: list[Path] = Field(description="Edited paths for this invocation.")


class StopInput(SessionInput):
    continuation: bool = Field(description="Whether a stop already triggered a retry.")


type HookInput = PostEditInput | StopInput


class Harness(StrictModel):
    """Decode one invocation and deliver its diagnostics."""

    report_errors: ClassVar[bool] = True
    event: HookEvent = Field(description="Hook operation requested by the CLI.")
    request: HookInput = Field(description="Decoded input from the agent.")

    @classmethod
    def parse(cls, data: object, event: HookEvent) -> Self | None:
        """This harness for the decoded JSON, or None when it is another's."""
        payload = HookPayload.model_validate(data)
        if not cls.matches(payload):
            return None
        return cls(event=event, request=cls.decode(payload, event))

    @staticmethod
    def matches(_payload: HookPayload) -> bool:
        return True

    @classmethod
    def decode(cls, payload: HookPayload, event: HookEvent) -> HookInput:
        directory = payload.resolve_directory()
        if event == "post-edit":
            return PostEditInput(
                directory=directory,
                session_id=payload.session_id,
                paths=payload.list_edited_paths(directory),
            )
        return StopInput(
            directory=directory,
            session_id=payload.session_id,
            continuation=payload.is_stop_continuation(),
        )

    def write(self, text: str) -> HookResult:  # pylint: disable=no-self-use
        return HookResult(stderr=text + "\n", exit_code=2)


class Cursor(Harness):
    @staticmethod
    def matches(payload: HookPayload) -> bool:
        # rulepack recognizes afterFileEdit but does not register for it.
        events = {"afterFileEdit", *CURSOR_SETUP.events.values()}
        return payload.hook_event_name in events or bool(payload.conversation_id)

    @classmethod
    def decode(cls, payload: HookPayload, event: HookEvent) -> HookInput:
        request = super().decode(payload, event)
        if payload.hook_event_name != "afterFileEdit":
            return request.model_copy(
                update={"session_id": request.session_id or payload.conversation_id}
            )
        # The agent never reads this event's response, so leave the findings to stop.
        return (
            request.model_copy(update={"paths": []})
            if isinstance(request, PostEditInput)
            else request
        )

    def write(self, text: str) -> HookResult:
        field = "followup_message" if self.event == "stop" else "additional_context"
        return HookResult(stdout=json.dumps({field: text}))


class ToolCall(BaseModel):
    name: str
    args: dict[str, object] = Field(
        description="Tool arguments; `Path` names the edited file."
    )


class AntigravityEvent(BaseModel):
    name: str = Field(alias=EVENT_NAME_KEY)
    conversation: str = Field(
        default="",
        alias="conversationId",
        description="Key for the findings already reported.",
    )
    cwd: Path | None = None
    workspaces: list[Path] = Field(
        default_factory=list,
        alias="workspacePaths",
        description="Without `cwd`, the folder holding the edit, else the first one.",
    )
    tool: ToolCall | None = Field(
        default=None,
        alias="toolCall",
        description="The tool call; None when the event has none.",
    )
    continuation: StrictBool = Field(
        default=False,
        alias="continuationActive",
        description="Whether a stop hook already continued the agent.",
    )
    error: str = Field(
        default="", description="The tool's error, empty when it succeeded."
    )
    result: str | None = Field(
        default=None, description="The tool's output, if the event carries one."
    )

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
    result: str = Field(
        description="Original tool output; empty for Stop or an event without one."
    )

    @classmethod
    def parse(cls, data: object, event: HookEvent) -> Self | None:
        if not isinstance(data, dict) or EVENT_NAME_KEY not in data:
            return None
        incoming = AntigravityEvent.model_validate(data)
        editing = event == "post-edit"
        if incoming.name != ANTIGRAVITY_SETUP.events[event]:
            raise ValueError("Unexpected Antigravity hook event")
        directory = incoming.cwd
        path = incoming.edited_path if editing else None
        if directory is None:
            directory = next(
                (
                    root
                    for root in incoming.workspaces
                    if path and path.resolve().is_relative_to(root.resolve())
                ),
                None,
            )
            if directory is None and incoming.workspaces:
                directory = incoming.workspaces[0]
        if directory is None:
            raise ValueError("Missing Antigravity workspace")
        directory = directory.resolve()
        request = (
            PostEditInput(
                directory=directory,
                session_id=incoming.conversation,
                paths=[(directory / path).resolve()] if path else [],
            )
            if editing
            else StopInput(
                directory=directory,
                session_id=incoming.conversation,
                continuation=incoming.continuation,
            )
        )
        result = (incoming.result or "") if editing else ""
        return cls(event=event, request=request, result=result)

    def write(self, text: str) -> HookResult:
        response = (
            {"decision": "continue", "reason": text}
            if self.event == "stop"
            else {"overwriteResult": f"{self.result}\n\n{text}"}
        )
        return HookResult(stdout=json.dumps(response) + "\n")


def select_harness(raw: str, event: HookEvent) -> Harness:
    data = json.loads(raw)
    harnesses = (Antigravity, Cursor, Harness)
    return next(
        harness
        for candidate in harnesses
        if (harness := candidate.parse(data, event)) is not None
    )
