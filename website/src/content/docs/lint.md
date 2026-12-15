---
title: "Run checks"
---

Run `rulepack lint` from your repository root to scan the whole repository with your checks and the selected packs' checks. Findings fail the command at every severity.

`rulepack lint --json-details` adds `column`, `end_line`, `end_column` and `note` to the usual JSON scan findings. Lines and columns are one-based. Columns count Unicode code points and the end position is exclusive. A missing note is `null`. Rule author notes are flattened to one line, with control characters replaced by spaces and whitespace collapsed, then limited to 240 characters.

- Run `rulepack lint --changed` to scan changed files.
- Run `rulepack lint --files FILE ...` to scan given files.

See the [lint reference](/reference/#rulepack-lint) for file selection, exit codes, and additional flags.

## Test the checks

`rulepack test` checks the checks rather than your code. It runs the rule tests, verifies that each `[fixtures].invalid` path still triggers a check, and validates `packs.toml` in a pack source. Run it when you change a check, its tests, or the pack selection:

- Run `rulepack test` to run every step.
- Run `rulepack test --only rules` to run only the rule tests.

See the [test reference](/reference/#rulepack-test) for the steps.

## Check agent edits

To show findings to a coding agent as it edits, set up [agent hooks](/agent-hooks/).
