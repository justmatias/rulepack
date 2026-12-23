---
title: "Why rulepack"
description: "Turn recurring review comments into deterministic, versioned ast-grep checks."
---

Coding agents write more of your code every day, and reviewing it means repeating the same corrections: a bare `except:`, a `time.sleep()` in a test, a missing `Self` return annotation, or a `print()` left behind.

Prose instructions in Markdown (`AGENTS.md`, `CLAUDE.md`) help, but agents follow prose only some of the time, and every rule in prose consumes context on every conversation. Regex linters miss syntax structure and trigger false positives.

**rulepack** turns repeatable preferences into static, deterministic [ast-grep](https://ast-grep.github.io/) checks that run in milliseconds with zero LLM calls.

## How the pieces fit together

1. **Checks and rule tests**: A [check](/learn/checks-and-tests/#check) matches an AST pattern and reports a clear fix message. A [rule test](/learn/checks-and-tests/#rule-test) proves what it accepts and rejects.
2. **Packs, sources, and locks**: A [pack](/learn/packs-and-sources/#pack) groups checks in a Git [source](/learn/packs-and-sources/#source). Each consumer repo pins an exact commit in a [lock](/learn/packs-and-sources/#lock) so rules never drift silently.
3. **Scans and overrides**: [`rulepack lint`](/reference/#rulepack-lint) runs a [scan](/learn/scanning-and-overrides/#scan) across the repo or `--changed` files. [Overrides](/learn/scanning-and-overrides/#override) let a repo disable or adjust a pack check without forking the pack.
4. **Agent hooks**: [Agent hooks](/learn/agent-hooks/#agent-hook) run checks as the agent edits, so violations are fixed before you ever see the diff.

## Where to go next

Continue in learning order with [Checks and rule tests](/learn/checks-and-tests/), or jump straight into the [CLI quick start](/quick-starts/cli/).
