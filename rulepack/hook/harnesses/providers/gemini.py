import json
import sys

from rulepack.hook.harnesses.harness import Harness
from rulepack.hook.harnesses.payload import HookPayload


class Gemini(Harness):
    @staticmethod
    def matches(payload: HookPayload, event: str) -> bool:
        return (event, payload.hook_event_name) in {
            ("post-edit", "AfterTool"),
            ("stop", "AfterAgent"),
        }

    def write(self, text: str) -> int:
        if self.payload.hook_event_name == "AfterAgent":
            return super().write(text)
        json.dump({"hookSpecificOutput": {"additionalContext": text}}, sys.stdout)
        return 0
