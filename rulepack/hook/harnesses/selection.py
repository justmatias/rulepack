import json

from rulepack.hook.events import HookEvent

from .harness import Harness
from .providers import Antigravity, Cursor


def select_harness(raw: str, event: HookEvent) -> Harness:
    data = json.loads(raw)
    providers = (Antigravity, Cursor, Harness)
    return next(
        harness
        for provider in providers
        if (harness := provider.parse(data, event)) is not None
    )
