from rulepack.hook.harnesses.harness import Harness
from rulepack.hook.harnesses.payload import HookPayload


class Claude(Harness):
    @staticmethod
    def matches(payload: HookPayload, _event: str) -> bool:
        return payload.tool_name in {"Edit", "Write", "MultiEdit"}
