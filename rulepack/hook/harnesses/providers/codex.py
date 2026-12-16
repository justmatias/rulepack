from rulepack.hook.harnesses.harness import Harness
from rulepack.hook.harnesses.payload import HookPayload


class Codex(Harness):
    @staticmethod
    def matches(payload: HookPayload, _event: str) -> bool:
        return payload.tool_name == "apply_patch"
