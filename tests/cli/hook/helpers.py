import subprocess
from collections.abc import Callable
from functools import partial

import pytest
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from rulepack.engine import Finding
from rulepack.utils import Settings
from rulepack.utils.settings import RuntimeSettings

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


def reload_timing_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Re-read the timing switch, which `Settings` otherwise reads only at import."""
    monkeypatch.setattr(
        Settings,
        "RULEPACK_TIMING_ENABLED",
        RuntimeSettings().RULEPACK_TIMING_ENABLED,
    )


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


def make_claude_hooks(
    *, matcher: str = "Edit|MultiEdit|Write", post_edit: str = "rulepack hook post-edit"
) -> dict[str, object]:
    return {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": matcher,
                    "hooks": [{"type": "command", "command": post_edit}],
                }
            ],
            "Stop": [{"hooks": [{"type": "command", "command": "rulepack hook stop"}]}],
        }
    }


class HookFileCase(BaseModel):
    in_home: bool = Field(description="Whether the file sits in the user's home.")
    path: str = Field(description="File path relative to the project or home.")
    document: dict[str, object] = Field(description="The documented setup.")
    manual_check: str = Field(description="Line doctor prints for the manual step.")


ANTIGRAVITY_HOOKS: dict[str, object] = {
    "rulepack": {
        "PostToolUse": [
            {
                "matcher": "^(write_file|edit_file)$",
                "hooks": [{"type": "command", "command": "rulepack hook post-edit"}],
            }
        ],
        "Stop": [{"type": "command", "command": "rulepack hook stop"}],
    }
}

DOCUMENTED_HOOK_FILES = {
    "claude": HookFileCase(
        in_home=False,
        path=".claude/settings.json",
        document=make_claude_hooks(),
        manual_check="CHECK Claude Code: Claude Code reads hooks when a session starts.",
    ),
    "claude-user-matching-every-tool": HookFileCase(
        in_home=True,
        path=".claude/settings.json",
        document=make_claude_hooks(matcher="*"),
        manual_check="CHECK Claude Code: Claude Code reads hooks when a session starts.",
    ),
    "codex": HookFileCase(
        in_home=True,
        path=".codex/hooks.json",
        document=make_claude_hooks(matcher="apply_patch"),
        manual_check="CHECK Codex: Codex runs a project's hooks only after you trust",
    ),
    "cursor": HookFileCase(
        in_home=False,
        path=".cursor/hooks.json",
        document={
            "version": 1,
            "hooks": {
                "postToolUse": [
                    {
                        "command": "rulepack hook post-edit",
                        "matcher": "Write|StrReplace|search_replace",
                    }
                ],
                "stop": [{"command": "rulepack hook stop"}],
            },
        },
        manual_check="CHECK Cursor: Cursor shows findings only through postToolUse",
    ),
    "antigravity-workspace": HookFileCase(
        in_home=False,
        path=".agents/hooks.json",
        document=ANTIGRAVITY_HOOKS,
        manual_check="CHECK Antigravity: Antigravity applies post-edit findings",
    ),
    "antigravity-user": HookFileCase(
        in_home=True,
        path=".gemini/config/hooks.json",
        document=ANTIGRAVITY_HOOKS,
        manual_check="CHECK Antigravity: Antigravity applies post-edit findings",
    ),
}


def remove_hook_event(
    document: dict[str, object], harness_event: str
) -> dict[str, object]:
    """A copy of a hook file without one harness event."""
    return {
        key: {name: value for name, value in table.items() if name != harness_event}
        if isinstance(table, dict)
        else table
        for key, table in document.items()
    }


class CoverageCase(BaseModel):
    harness: str = Field(description="Harness name doctor prints.")
    project_path: str = Field(description="Hook file relative to the project.")
    user_path: str = Field(description="Hook file relative to the home directory.")
    document: dict[str, object] = Field(description="Registers both events once.")
    post_edit_event: str = Field(description="Harness event that runs post-edit.")
    stop_event: str = Field(description="Harness event that runs stop.")
    hook_set: str = Field(default="", description="Set doctor names before events.")


COVERAGE_CASES = {
    "claude": CoverageCase(
        harness="Claude Code",
        project_path=".claude/settings.json",
        user_path=".claude/settings.json",
        document=DOCUMENTED_HOOK_FILES["claude"].document,
        post_edit_event="PostToolUse",
        stop_event="Stop",
    ),
    "codex": CoverageCase(
        harness="Codex",
        project_path=".codex/hooks.json",
        user_path=".codex/hooks.json",
        document=DOCUMENTED_HOOK_FILES["codex"].document,
        post_edit_event="PostToolUse",
        stop_event="Stop",
    ),
    "cursor": CoverageCase(
        harness="Cursor",
        project_path=".cursor/hooks.json",
        user_path=".cursor/hooks.json",
        document=DOCUMENTED_HOOK_FILES["cursor"].document,
        post_edit_event="postToolUse",
        stop_event="stop",
    ),
    "antigravity": CoverageCase(
        harness="Antigravity",
        project_path=".agents/hooks.json",
        user_path=".gemini/config/hooks.json",
        document=ANTIGRAVITY_HOOKS,
        post_edit_event="PostToolUse",
        stop_event="Stop",
        hook_set="set 'rulepack' ",
    ),
}


class PostEditUnderStopCase(BaseModel):
    command: str = Field(description="Command registered beside stop, under Stop.")
    reported_missing: bool = Field(description="Whether post-edit counts as missing.")


POST_EDIT_UNDER_STOP = {
    "wrong harness event counts": PostEditUnderStopCase(
        command="rulepack hook post-edit", reported_missing=False
    ),
    "unknown event does not count": PostEditUnderStopCase(
        command="rulepack hook postedit", reported_missing=True
    ),
}


class BrokenHookCase(BaseModel):
    document: dict[str, object] = Field(description="A broken Claude Code setup.")
    failure: str = Field(description="End of the FAIL line, after the file path.")


BROKEN_CLAUDE_HOOKS = {
    "matcher misses an edit tool": BrokenHookCase(
        document=make_claude_hooks(matcher="Write"),
        failure=" PostToolUse: Matcher 'Write' misses Edit, so those edits are not scanned.",
    ),
    "invalid matcher": BrokenHookCase(
        document=make_claude_hooks(matcher="Edit("),
        failure=" PostToolUse: Matcher 'Edit(' is not a valid regular expression",
    ),
    "unknown hook event": BrokenHookCase(
        document=make_claude_hooks(post_edit="rulepack hook postedit"),
        failure=" PostToolUse: `rulepack hook postedit` is not a hook event.",
    ),
    "unbalanced quote": BrokenHookCase(
        document=make_claude_hooks(post_edit='rulepack hook "'),
        failure=' PostToolUse: `rulepack hook "` is not a hook event.',
    ),
    "stop under the edit event": BrokenHookCase(
        document=make_claude_hooks(post_edit="rulepack hook stop"),
        failure=" PostToolUse: Claude Code runs `rulepack hook stop` on PostToolUse.",
    ),
    "missing executable": BrokenHookCase(
        document=make_claude_hooks(
            post_edit="missing-tool run rulepack hook post-edit"
        ),
        failure=" PostToolUse: 'missing-tool' is not on this shell's PATH.",
    ),
    "malformed table": BrokenHookCase(
        document={"hooks": {"Stop": {"command": "rulepack hook stop"}}},
        failure=": Cannot read hooks:",
    ),
}
