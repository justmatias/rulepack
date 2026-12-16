from .harness import Harness
from .payload import HookPayload
from .providers import Claude, Codex, Cursor, Gemini


def select_harness(raw: str, event: str) -> Harness:
    payload = HookPayload.model_validate_json(raw)
    if Gemini.matches(payload, event):
        return Gemini(payload=payload)
    if Cursor.matches(payload, event):
        return Cursor(payload=payload)
    if Codex.matches(payload, event):
        return Codex(payload=payload)
    if Claude.matches(payload, event):
        return Claude(payload=payload)
    return Harness(payload=payload)
