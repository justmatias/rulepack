from typing import Annotated

from pydantic import Discriminator, Tag, TypeAdapter

from .harness import Harness
from .payload import HookPayload
from .providers import Antigravity, AntigravityEvent, Claude, Codex, Cursor


def _identify_payload(data: object) -> str:
    return "antigravity" if AntigravityEvent.matches(data) else "standard"


type AgentPayload = Annotated[
    Annotated[AntigravityEvent, Tag("antigravity")]
    | Annotated[HookPayload, Tag("standard")],
    Discriminator(_identify_payload),
]

PAYLOAD_ADAPTER = TypeAdapter(AgentPayload)


def select_harness(raw: str, event: str) -> Harness:
    payload = PAYLOAD_ADAPTER.validate_json(raw)
    if isinstance(payload, AntigravityEvent):
        return Antigravity.from_event(payload, event)
    if Cursor.matches(payload, event):
        return Cursor(payload=payload)
    if Codex.matches(payload, event):
        return Codex(payload=payload)
    if Claude.matches(payload, event):
        return Claude(payload=payload)
    return Harness(payload=payload)
