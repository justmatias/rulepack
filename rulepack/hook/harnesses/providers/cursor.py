from rulepack.hook.harnesses.harness import Harness, HookInput
from rulepack.hook.harnesses.payload import HookPayload


class Cursor(Harness):
    @staticmethod
    def matches(payload: HookPayload, _event: str) -> bool:
        return payload.hook_event_name in {"afterFileEdit", "stop"} or bool(
            payload.conversation_id
        )

    def normalize(self, event: str) -> HookInput:
        request = super().normalize(event)
        request.session_id = request.session_id or self.payload.conversation_id
        return request
