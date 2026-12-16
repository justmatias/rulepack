import json

from .harness import Harness
from .payload import HookPayload
from .providers import Antigravity, Claude, Codex, Cursor


def select_harness(raw: str, event: str) -> Harness:
    data = json.loads(raw)
    if Antigravity.matches(data):
        return Antigravity.from_payload(data, event)

    payload = HookPayload.model_validate(data)
    for provider in (Cursor, Codex, Claude):
        if provider.matches(payload, event):
            return provider(payload=payload)
    return Harness(payload=payload)
