# Run checks

Run `rulepack lint` from your repository root to scan the whole repository and run the configured rule tests. Scan findings fail the command at every severity.

- Run `rulepack lint --changed` to scan changed files.
- Run `rulepack lint --only scan` to skip rule tests.
- Run `rulepack lint --only test` to run only rule tests.

See the [lint reference](reference.md#rulepack-lint) for file selection, exit codes, and additional flags.

## Check agent edits

`rulepack hook post-edit` scans the files an agent just edited, and `rulepack hook stop` scans the changed files when the agent stops. Both read a Claude Code, Codex or Cursor hook payload on stdin and report findings so the agent fixes them in the same session. In Claude Code, add them to `.claude/settings.json`:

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

- Hooks run in repos with a `.rulepack.toml`. Put personal rules in `~/.config/rulepack/lint/rules/` to use them alongside repo checks and enable hooks in repos without a config. Project rules take precedence when IDs match. `[hooks] enabled = false` turns hooks off for a repo. Standalone `rulepack lint` uses project checks and selected packs.
- Stop reports the same findings only once per session.
- A run that fails or takes longer than `[hooks] timeout` (10 seconds by default) logs a warning and lets the agent continue.
- Hooks read the pack sources from the cache. When a locked commit is not cached yet, the hook fetches it within that time budget, so run `rulepack packs lock` once after cloning to fill the cache up front.
