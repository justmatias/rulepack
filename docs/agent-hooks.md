# Agent hooks

Agent hooks show the checks' findings to a coding agent while it works, so it fixes them in the same session, before you see the diff.

- `rulepack hook post-edit` scans the files the agent just edited.
- `rulepack hook stop` scans the changed files when the agent finishes its turn, and reports the same findings only once per session.

Both read the agent's hook payload on stdin. When they find something, they write the findings to stderr and exit 2, which Claude Code and Codex pass to the model. Otherwise they exit 0 and print nothing.

Findings show `file:start_line:start_column-end_line:end_column`. Lines and columns are one-based, columns count Unicode code points, and the end is exclusive. Add `--notes` to either hook command to show one rule author note per rule ID in each report. Notes are flattened to a single line and capped at 240 characters.

## Claude Code

Add the hooks to `.claude/settings.json`:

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

## Codex

Add the hooks to `.codex/hooks.json`. Codex edits files with `apply_patch`, and rulepack reads the edited paths from the patch:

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

Codex runs a project's hooks only after you trust them: review them with `/hooks`. See the [Codex hooks documentation](https://learn.chatgpt.com/docs/hooks).

## Cursor

Add the hooks to `.cursor/hooks.json`:

```json
{
  "version": 1,
  "hooks": {
    "afterFileEdit": [{ "command": "rulepack hook post-edit" }],
    "stop": [{ "command": "rulepack hook stop" }]
  }
}
```

!!! warning
    Cursor runs both hooks, but its hooks documentation doesn't say it passes a hook's stderr to the agent, so the agent may not see the findings. Cursor's stop payload also has no `session_id`, so the stop hook can't tell one session's findings from another's.

## When hooks run

- Hooks run in repos with a `.rulepack.toml`. `[hooks] enabled = false` turns them off for a repo.
- When `rulepack lint` completes with a failed scan—either rule findings or an engine error such as a broken rule file—the hook writes those findings or diagnostic messages to stderr and exits 2.
- On `stop`, that formatted output (including engine error messages) is deduplicated per session and project root: identical output is suppressed after the first report until a clean run resets the marker.
- When the hook cannot run lint (invalid payload, missing pack or config error, or `rulepack lint` failing before producing scan results) or exceeds `[hooks] timeout` (10 seconds by default), it logs a warning to stderr and exits 0 so the agent can continue.
- Hooks read the pack sources from the cache. When a locked commit is not cached yet, the hook fetches it within that time budget, so run `rulepack packs lock` once after cloning to fill the cache up front.

| Case | Exit code | Output and `stop` behavior |
| --- | --- | --- |
| Genuine finding | `2` | Writes formatted findings to stderr (`stop` reports once per session until resolved). |
| Broken rule (engine error) | `2` | Writes lint diagnostic messages to stderr (`stop` reports once per session until resolved). |
| Timeout (`[hooks] timeout`) or lint startup failure | `0` | Logs a warning to stderr and lets the agent continue; does not update `stop` deduplication. |

## Personal rules

Put ast-grep rule files in `~/.config/rulepack/lint/rules/` to apply your own preferences in every repo you work in. Hooks scan with them alongside the repo's checks and selected packs, and also run in repos without a `.rulepack.toml`. A project rule with the same ID takes precedence. Personal rules apply only to agent hooks: `rulepack lint`, pre-commit and CI use the repo's checks and selected packs.
