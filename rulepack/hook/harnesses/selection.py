from .harness import Harness
from .payload import HookPayload
from .providers import Claude, Codex, Cursor


def select_harness(raw: str, event: str) -> Harness:
    payload = HookPayload.model_validate_json(raw)
    if Cursor.matches(payload, event):
        return Cursor(payload=payload, event=event)
    if Codex.matches(payload, event):
        return Codex(payload=payload, event=event)
    if Claude.matches(payload, event):
        return Claude(payload=payload, event=event)
    return Harness(payload=payload, event=event)
