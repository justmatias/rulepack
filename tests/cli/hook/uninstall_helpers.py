from pydantic import BaseModel, Field


class RemovalCase(BaseModel):
    before: dict[str, object] = Field(description="Claude Code settings.")
    after: dict[str, object] = Field(description="`before` after uninstall.")


def make_group(*commands: str) -> dict[str, object]:
    return {"hooks": [{"type": "command", "command": item} for item in commands]}


REMOVAL_CASES = {
    "hand-added with options": RemovalCase(
        before={
            "hooks": {
                "Stop": [make_group("uv run rulepack hook stop --min-severity hint")]
            },
            "model": "opus",
        },
        after={"model": "opus"},
    ),
    "shared group": RemovalCase(
        before={"hooks": {"Stop": [make_group("notify", "rulepack hook stop 2>&1")]}},
        after={"hooks": {"Stop": [make_group("notify")]}},
    ),
    "already empty containers": RemovalCase(
        before={
            "hooks": {
                "PreToolUse": [],
                "Notification": [{"hooks": []}],
                "Stop": [make_group("rulepack hook stop")],
            }
        },
        after={"hooks": {"PreToolUse": [], "Notification": [{"hooks": []}]}},
    ),
}
