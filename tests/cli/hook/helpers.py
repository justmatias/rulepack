import subprocess
from collections.abc import Callable
from functools import partial

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from rulepack.core.models.lint import Finding

QUIET = (0, "", "")

CURSOR_EDIT: dict[str, object] = {
    "hook_event_name": "postToolUse",
    "tool_name": "StrReplace",
    "tool_input": {"path": "target.py", "old_string": "old", "new_string": "new"},
    "conversation_id": "cursor",
    "generation_id": "cursor-generation",
    "cursor_version": "3.34.23",
}

CURSOR_STOP: dict[str, object] = {
    "hook_event_name": "stop",
    "conversation_id": "cursor",
    "generation_id": "cursor-generation",
    "cursor_version": "3.34.23",
    "status": "completed",
}

type ReadReport = Callable[[subprocess.CompletedProcess[str]], str]


def build_hook_arguments(*, event: str, min_severity: str | None) -> list[str]:
    """The arguments that follow `rulepack hook`."""
    if min_severity is None:
        return [event]
    return [event, "--min-severity", min_severity]


def read_stderr_report(result: subprocess.CompletedProcess[str]) -> str:
    assert (result.returncode, result.stdout) == (2, "")
    return result.stderr


def format_hook_finding(finding: Finding) -> str:
    """The line a hook prints for a single lint finding."""
    return f"{finding.file}:{finding.line} {finding.rule}: {finding.message}"


class ThresholdCase(BaseModel):
    event: str = Field(description="Hook event name.")
    min_severity: str | None = Field(
        default=None, description="Optional --min-severity flag."
    )
    severities: set[str] = Field(description="Severities the hook reports.")


def read_cursor_message(result: subprocess.CompletedProcess[str], field: str) -> str:
    assert result.returncode == 0
    response = TypeAdapter(dict[str, str]).validate_json(result.stdout)
    message = response[field]
    assert response == {field: message}
    return message


read_cursor_context = partial(read_cursor_message, field="additional_context")

read_cursor_followup = partial(read_cursor_message, field="followup_message")


class HarnessCase(BaseModel):
    edit: dict[str, object] = Field(description="Post-edit payload.")
    stop: dict[str, object] = Field(description="Stop payload in the same session.")
    retry: dict[str, object] = Field(description="Fields that mark a stop retry.")
    read_edit_report: ReadReport = Field(description="Reads the post-edit report.")
    read_stop_report: ReadReport = Field(description="Reads the stop report.")


class AntigravityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overwriteResult: str | None = None
    decision: str | None = None
    reason: str | None = None
