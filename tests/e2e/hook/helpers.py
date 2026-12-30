import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from rulepack.core.models.lint import Finding
from tests.e2e.helpers import CliProject, RunCommand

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


@dataclass(frozen=True)
class HookProject(CliProject):
    invoke_hook: RunCommand
    invoke_hook_process: RunCommand

    def hook(
        self,
        *,
        event: str,
        min_severity: str | None = None,
        payload: Mapping[str, object] | None = None,
        **fields: object,
    ) -> subprocess.CompletedProcess[str]:
        return self.invoke_hook(
            repository=self.root,
            event=event,
            min_severity=min_severity,
            **(payload or {}),
            **fields,
        )

    def hook_process(
        self,
        event: str,
        *,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        return self.invoke_hook_process(
            repository=self.root,
            event=event,
            min_severity=min_severity,
            **payload,
        )

    def post_edit(
        self, file_path: str = "target.py"
    ) -> subprocess.CompletedProcess[str]:
        return self.hook(event="post-edit", tool_input={"file_path": file_path})


def build_hook_arguments(*, event: str, min_severity: str | None) -> list[str]:
    if min_severity is None:
        return [event]
    return [event, "--min-severity", min_severity]


def read_stderr_report(result: subprocess.CompletedProcess[str]) -> str:
    assert (result.returncode, result.stdout) == (2, "")
    return result.stderr


def format_hook_finding(finding: Finding) -> str:
    return f"{finding.file}:{finding.line} {finding.rule}: {finding.message}"


class ThresholdCase(BaseModel):
    event: str
    min_severity: str | None = Field(default=None)
    severities: set[str]


def read_cursor_message(result: subprocess.CompletedProcess[str], field: str) -> str:
    assert result.returncode == 0
    response = TypeAdapter(dict[str, str]).validate_json(result.stdout)
    message = response[field]
    assert response == {field: message}
    return message


read_cursor_context = partial(read_cursor_message, field="additional_context")

read_cursor_followup = partial(read_cursor_message, field="followup_message")


class HarnessCase(BaseModel):
    edit: dict[str, object]
    stop: dict[str, object]
    retry: dict[str, object]
    read_edit_report: ReadReport
    read_stop_report: ReadReport


class AntigravityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overwriteResult: str | None = None
    decision: str | None = None
    reason: str | None = None
