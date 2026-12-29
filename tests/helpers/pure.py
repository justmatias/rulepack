from pathlib import Path

from pydantic import BaseModel, Field

from rulepack.core.models.rules import RuleDocument

INVERTED_SAMPLE_ERROR_TEST = (
    "id: sample-error\n"
    "valid:\n"
    "  - |\n"
    "    try:\n"
    "        run()\n"
    "    except:\n"
    "        pass\n"
    "invalid:\n"
    "  - 'x = 1'\n"
)


def find_git_maintenance_locks_to_ignore(directory: str, names: list[str]) -> set[str]:
    is_git_objects_directory = Path(directory).parts[-2:] == (".git", "objects")
    if not is_git_objects_directory:
        return set()
    return {"maintenance.lock"} & set(names)


def list_relative_names(paths: list[Path], repository: Path) -> list[str]:
    return [path.relative_to(repository).as_posix() for path in paths]


def build_rule_document(check_id: str) -> RuleDocument:
    return RuleDocument(id=check_id, body={"id": check_id})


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
