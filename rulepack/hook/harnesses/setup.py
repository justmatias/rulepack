from pydantic import Field

from rulepack.core.shared import StrictModel
from rulepack.hook.events import HookEvent


class HarnessSetup(StrictModel):
    """Where one agent harness keeps its hooks and how rulepack registers in them."""

    name: str = Field(description="Harness name shown to the user.")
    slug: str = Field(description="Value of `--harness` that selects it.")
    project_files: tuple[str, ...] = Field(
        description="Hook files relative to the project root."
    )
    user_files: tuple[str, ...] = Field(
        description="Hook files relative to the home directory."
    )
    events: dict[HookEvent, str] = Field(
        description="Harness event that should run each rulepack hook event."
    )
    edit_tools: tuple[str, ...] = Field(
        description="Tool names the post-edit matcher must select."
    )
    matcher: str = Field(description="Documented post-edit matcher.")
    named_sets: bool = Field(
        default=False,
        description="Whether the file maps hook set names to event tables.",
    )
    manual_check: str = Field(
        description="A step that static configuration cannot verify."
    )
    flat_events: dict[HookEvent, dict[str, str]] = Field(
        default_factory=dict,
        description="Hook events registered as a bare handler instead of a matcher"
        " group, with the fields it carries beside its command and matcher.",
    )
    new_file_fields: dict[str, int] = Field(
        default_factory=dict, description="Fields only a new hook file starts with."
    )


CLAUDE_SETUP = HarnessSetup(
    name="Claude Code",
    slug="claude",
    project_files=(".claude/settings.json", ".claude/settings.local.json"),
    user_files=(".claude/settings.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("Edit", "Write"),
    matcher="Edit|MultiEdit|Write",
    manual_check=(
        "Claude Code reads hooks when a session starts. After changing them,"
        " restart the session or review them with /hooks."
    ),
)
CODEX_SETUP = HarnessSetup(
    name="Codex",
    slug="codex",
    project_files=(".codex/hooks.json",),
    user_files=(".codex/hooks.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("apply_patch",),
    matcher="apply_patch",
    manual_check=(
        "Codex runs a project's hooks only after you trust them."
        " Review them with /hooks."
    ),
)
CURSOR_SETUP = HarnessSetup(
    name="Cursor",
    slug="cursor",
    project_files=(".cursor/hooks.json",),
    user_files=(".cursor/hooks.json",),
    events={"post-edit": "postToolUse", "stop": "stop"},
    edit_tools=("Write", "StrReplace"),
    matcher="Write|StrReplace|search_replace",
    flat_events={"post-edit": {}, "stop": {}},
    new_file_fields={"version": 1},
    manual_check=(
        "Cursor shows findings only through postToolUse additional_context and"
        " the stop followup_message. Confirm that both reach the agent in a"
        " session."
    ),
)
ANTIGRAVITY_SETUP = HarnessSetup(
    name="Antigravity",
    slug="antigravity",
    project_files=(".agents/hooks.json",),
    user_files=(".gemini/config/hooks.json",),
    events={"post-edit": "PostToolUse", "stop": "Stop"},
    edit_tools=("write_file", "edit_file"),
    matcher="^(write_file|edit_file)$",
    named_sets=True,
    flat_events={"stop": {"type": "command"}},
    manual_check=(
        "Antigravity applies post-edit findings with overwriteResult, which"
        " needs App 2.38.0 or CLI 1.5.22 or later."
    ),
)
HARNESS_SETUPS = (
    CLAUDE_SETUP,
    CODEX_SETUP,
    CURSOR_SETUP,
    ANTIGRAVITY_SETUP,
)
