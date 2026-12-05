# Run checks

Run `rulepack lint` from your repository root to scan the whole repository and run the configured rule tests. Scan findings fail the command at every severity.

`rulepack lint --json-details` adds `column`, `end_line`, `end_column` and `note` to the usual JSON scan findings. Lines and columns are one-based. Columns count Unicode code points and the end position is exclusive. A missing note is `null`. Rule author notes are flattened to one line, with control characters replaced by spaces and whitespace collapsed, then limited to 240 characters.

- Run `rulepack lint --changed` to scan changed files.
- Run `rulepack lint --only scan` to skip rule tests.
- Run `rulepack lint --only test` to run only rule tests.

See the [lint reference](reference.md#rulepack-lint) for file selection, exit codes, and additional flags.

## Check agent edits

To show findings to a coding agent as it edits, set up [agent hooks](agent-hooks.md).
