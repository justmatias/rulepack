import json
import sys

from rulepack.hook.harnesses.harness import Harness, HookInput
from rulepack.hook.harnesses.payload import HookPayload
from rulepack.hook.harnesses.setup import CURSOR_SETUP


class Cursor(Harness):
    @staticmethod
    def matches(payload: HookPayload) -> bool:
        # rulepack recognizes afterFileEdit but does not register for it.
        events = {"afterFileEdit", *CURSOR_SETUP.events.values()}
        return payload.hook_event_name in events or bool(payload.conversation_id)

    def normalize(self) -> HookInput:
        request = super().normalize()
        if self.payload.hook_event_name == "afterFileEdit":
            # The agent never reads this event's response, so leave the findings to stop.
            return request.model_copy(update={"paths": []})
        return request.model_copy(
            update={"session_id": request.session_id or self.payload.conversation_id}
        )

    def write(self, text: str) -> int:
        field = "followup_message" if self.event == "stop" else "additional_context"
        json.dump({field: text}, sys.stdout)
        return 0
