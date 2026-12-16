import json
import sys

from .payload import HookPayload


class HookDelivery:
    @staticmethod
    def write(text: str) -> int:
        sys.stderr.write(text + "\n")
        return 2


class GeminiAfterTool(HookDelivery):
    @staticmethod
    def write(text: str) -> int:
        json.dump({"hookSpecificOutput": {"additionalContext": text}}, sys.stdout)
        return 0


def select_delivery(event: str, payload: HookPayload) -> type[HookDelivery]:
    if event == "post-edit" and payload.hook_event_name == "AfterTool":
        return GeminiAfterTool
    return HookDelivery
