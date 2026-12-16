import json

from .harness import Harness
from .payload import HookPayload
from .providers import Antigravity, Claude, Codex, Cursor


def select_harness(raw: str, event: str) -> Harness:
    data = json.loads(raw)
    if isinstance(data, dict) and "hookEventName" in data:
        return Antigravity.parse_event(data, event)
    payload = HookPayload.model_validate(data)
    if Cursor.matches(payload, event):
        return Cursor(payload=payload)
    if Codex.matches(payload, event):
        return Codex(payload=payload)
    if Claude.matches(payload, event):
        return Claude(payload=payload)
    return Harness(payload=payload)
