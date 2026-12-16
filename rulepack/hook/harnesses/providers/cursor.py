import json
import sys

from rulepack.hook.harnesses.harness import Harness, HookInput
from rulepack.hook.harnesses.payload import HookPayload


class Cursor(Harness):
    cli_event: str = ""

    @staticmethod
    def matches(payload: HookPayload, _event: str) -> bool:
        return payload.hook_event_name in {
            "afterFileEdit",
            "postToolUse",
            "stop",
        } or bool(payload.conversation_id)

    def normalize(self, event: str) -> HookInput:
        self.cli_event = event
        request = super().normalize(event)
        if self.payload.hook_event_name == "afterFileEdit":
            # The agent never reads this event, so stop must still be able to report.
            request.session_id = ""
        else:
            request.session_id = request.session_id or self.payload.conversation_id
        if event == "post-edit" and not request.paths and self.payload.tool_input.path:
            request.paths = [
                (request.directory / self.payload.tool_input.path).resolve()
            ]
        return request

    def write(self, text: str) -> int:
        field = "followup_message" if self.cli_event == "stop" else "additional_context"
        json.dump({field: text}, sys.stdout)
        return 0
