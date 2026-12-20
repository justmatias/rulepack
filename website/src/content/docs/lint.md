---
title: "Run checks"
---

Run `rulepack lint` from your repository root to scan the whole repository with your checks and the selected packs' checks. Findings fail the command at every severity.

`rulepack lint --json` includes `column`, `end_line`, `end_column` and `note` on each scan finding. Lines and columns are one-based. Columns count Unicode code points and the end position is exclusive. A missing note is `null`. Rule author notes are flattened to one line, with control characters replaced by spaces and whitespace collapsed, then limited to 240 characters.

- Run `rulepack lint --changed` to scan changed files.
- Run `rulepack lint --files FILE ...` to scan given files. One `--files` with several paths, as pre-commit passes it, or one `--files` per path.

See the [lint reference](/reference/#rulepack-lint) for file selection, exit codes, and additional flags.

## Test the checks

Run [local rule tests](/own-checks/#test-it) with ast-grep. Pack authors can also run [`rulepack packs validate`](/reference/#rulepack-packs-validate) before publishing. Consumers only need `rulepack lint`.

## Check agent edits

To show findings to a coding agent as it edits, set up [agent hooks](/agent-hooks/).
