---
title: "Agent hooks quick start"
description: "Wire rulepack post-edit and stop hooks into Claude Code, Codex, Cursor, or Antigravity."
---

Connect [agent hooks](/learn/agent-hooks/#agent-hook) so your coding agent sees [check](/learn/checks-and-tests/#check) findings as it edits.

## Let your agent set it up

Paste this prompt into Claude Code, Codex, Cursor, or Antigravity:

```text
Set up rulepack in this repository using:
https://rulepack.vercel.app/quick-starts/agent-hooks/

1. Install rulepack if needed (`uv tool install rulepack`).
2. Run `rulepack init` and configure `.rulepack.toml`.
3. Wire `rulepack hook post-edit` and `rulepack hook stop`
   for my agent, then verify with `rulepack hook doctor`.
```

## 1. Configure your agent manually

Pick your agent and add the hook configuration:

### Claude Code (`.claude/settings.json`)

```json
{
  "hooks": {
    "PostToolUse": [
      { "matcher": "Edit|MultiEdit|Write", "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "rulepack hook stop" }] }
    ]
  }
}
```

### Codex (`.codex/hooks.json`)

```json
{
  "hooks": {
    "PostToolUse": [
      { "matcher": "apply_patch", "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "rulepack hook stop" }] }
    ]
  }
}
```

Trust the project hooks in Codex with `/hooks`.

### Cursor (`.cursor/hooks.json`)

```json
{
  "version": 1,
  "hooks": {
    "postToolUse": [
      { "command": "rulepack hook post-edit", "matcher": "Write|StrReplace|search_replace" }
    ],
    "stop": [{ "command": "rulepack hook stop" }]
  }
}
```

### Antigravity (`.agents/hooks.json`)

```json
{
  "rulepack": {
    "PostToolUse": [
      {
        "matcher": "^(write_file|edit_file)$",
        "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }]
      }
    ],
    "Stop": [{ "type": "command", "command": "rulepack hook stop" }]
  }
}
```

## 2. Verify the setup

```bash
rulepack hook doctor
```

See [`rulepack hook doctor`](/reference/#commands) and [Agent hooks](/learn/agent-hooks/) for severity thresholds, [session attribution](/learn/agent-hooks/#session-attribution), and [personal rules](/learn/agent-hooks/#personal-rule).
