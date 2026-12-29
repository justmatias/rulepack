import json
from pathlib import Path

from pydantic import BaseModel, Field

from .helpers import DOCUMENTED_HOOK_FILES, make_claude_hooks


class InstallCase(BaseModel):
    project_path: str = Field(description="File install writes in the project.")
    user_path: str = Field(description="File install writes in the home directory.")
    installed: dict[str, object] = Field(description="The documented setup.")
    populated: dict[str, object] = Field(description="Settings without rulepack.")
    merged: dict[str, object] = Field(description="`populated` after install.")


def render(document: dict[str, object], *, indent: int = 2) -> str:
    return json.dumps(document, indent=indent) + "\n"


def make_group_case(*, directory: str, name: str, matcher: str) -> InstallCase:
    """Claude Code and Codex, which nest handlers in matcher groups."""
    notify = {"hooks": [{"type": "command", "command": "notify"}]}
    format_edit = {"matcher": "Edit", "hooks": [{"type": "command", "command": "fmt"}]}
    post_edit = {
        "matcher": matcher,
        "hooks": [{"type": "command", "command": "rulepack hook post-edit"}],
    }
    stop = {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
    return InstallCase(
        project_path=f"{directory}/{name}",
        user_path=f"{directory}/{name}",
        installed=make_claude_hooks(matcher=matcher),
        populated={
            "model": "opus",
            "hooks": {"Stop": [notify], "PostToolUse": [format_edit]},
            "permissions": {"allow": ["Read"]},
        },
        merged={
            "model": "opus",
            "hooks": {"Stop": [notify, stop], "PostToolUse": [format_edit, post_edit]},
            "permissions": {"allow": ["Read"]},
        },
    )


CURSOR_DOCUMENT = DOCUMENTED_HOOK_FILES["cursor"].document
ANTIGRAVITY_DOCUMENT = DOCUMENTED_HOOK_FILES["antigravity-user"].document
FORMAT_SET = {"Stop": [{"type": "command", "command": "fmt"}], "note": []}

INSTALL_CASES = {
    "claude": make_group_case(
        directory=".claude", name="settings.json", matcher="Edit|MultiEdit|Write"
    ),
    "codex": make_group_case(
        directory=".codex", name="hooks.json", matcher="apply_patch"
    ),
    "cursor": InstallCase(
        project_path=".cursor/hooks.json",
        user_path=".cursor/hooks.json",
        installed=CURSOR_DOCUMENT,
        populated={"hooks": {"stop": [{"command": "notify"}]}, "extra": True},
        merged={
            "hooks": {
                "stop": [{"command": "notify"}, {"command": "rulepack hook stop"}],
                "postToolUse": [
                    {
                        "command": "rulepack hook post-edit",
                        "matcher": "Write|StrReplace|search_replace",
                    }
                ],
            },
            "extra": True,
        },
    ),
    "antigravity": InstallCase(
        project_path=".agents/hooks.json",
        user_path=".gemini/config/hooks.json",
        installed=ANTIGRAVITY_DOCUMENT,
        populated={"version": 1, "format": FORMAT_SET},
        merged={"version": 1, "format": FORMAT_SET, **ANTIGRAVITY_DOCUMENT},
    ),
}


class FileState(BaseModel):
    before: str | None = Field(description="Content before, None when missing.")
    after: str = Field(description="Content after install.")


def make_file_state(*, case: InstallCase, state: str) -> FileState:
    if state == "populated":
        return FileState(
            before=render(case.populated, indent=4),
            after=render(case.merged, indent=4),
        )
    if state == "installed":
        # Compact on purpose: a file with nothing to add is not reformatted.
        text = json.dumps(case.installed)
        return FileState(before=text, after=text)
    before = {"missing": None, "blank": " \n", "empty object": "{}"}[state]
    after = render(case.installed)
    return FileState(before=before, after=after.rstrip() if before == "{}" else after)


class ScopeCase(BaseModel):
    arguments: list[str] = Field(description="Flags of the install under test.")
    other_arguments: list[str] = Field(description="Flags that fill the other scope.")
    other_path: str = Field(description="The other scope's file, as shown.")


class ScopePaths(BaseModel):
    chosen: Path = Field(description="Settings file the case changes.")
    other: Path = Field(description="Settings file of the other scope.")


SCOPE_CASES = {
    "project": ScopeCase(
        arguments=[],
        other_arguments=["--global"],
        other_path="~/.claude/settings.json",
    ),
    "user": ScopeCase(
        arguments=["--global"],
        other_arguments=[],
        other_path=".claude/settings.json",
    ),
}
