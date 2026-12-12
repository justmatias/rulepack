---
name: lean-review
description: "Shrink code that already works without changing what it does: understand why each piece exists, look for concrete signals (dead code, needless wrappers, duplication, deep nesting, verbose constructs), apply one tested change at a time, and report the net lines removed. Use for /lean-review, simplify this, shrink this, cut the bloat, or when working code is heavier than it needs to be."
disable-model-invocation: true
license: MIT
metadata:
  adapted-from: "skills/code-simplification in addyosmani/agent-skills (https://github.com/addyosmani/agent-skills/tree/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee/skills/code-simplification). Thanks to Addy Osmani for the original."
  upstream-commit: "8c99fa36d90068c82d547f7c12a9d67a3e95f4ee"
  upstream-license: "MIT, Copyright (c) 2025 Addy Osmani, https://github.com/addyosmani/agent-skills/blob/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee/LICENSE"
---

# Lean review

Make working code smaller without changing what it does: same outputs, errors and side effects, in the same order, with existing tests passing unedited. A new contributor must understand the result at least as fast as the original; revert any change that needs decoding. The repo's conventions win over every signal below. For new code, use [lean](../lean/SKILL.md).

This skill edits files and does not commit unless asked.

| Invocation | Scope |
| --- | --- |
| `lean-review` | The branch's changes (`git diff <merge-base>...HEAD`) plus uncommitted ones |
| `lean-review <path or symbol>` | That file, folder or function |
| `lean-review --report` | Same scope; list opportunities, change nothing |

Skip code that is already minimal, that you do not yet understand, where the simpler version would be measurably slower on a hot path, or that is about to be rewritten. No drive-by refactors outside the scope.

## 1. Collect the conventions

Read the rules whose `globs` match the scope: the repo's `.mdc` rules folder (default `.cursor/rules/`), `AGENTS.md`, `CLAUDE.md` and `.claude/rules/*.md`. Then read the neighboring code for how it orders imports, names things, handles errors and annotates types.

## 2. Understand before touching

For anything you would change or remove, find its job, callers and callees, edge cases and the tests that pin them, and why it looks this way (`git blame`, `git log -L`). Code with no tests around the behavior gets a test first, or is left alone and reported. If you are unsure a change preserves behavior, do not make it.

## 3. Find the opportunities

Start from [the smell baseline](../diff-review/references/smell-baseline.md): each smell's usual fix is the change to make. Add these function-level signals. A repo rule that endorses a pattern wins, and a signal a linter already enforces is out of scope.

| Signal | Usual simplification |
| --- | --- |
| Three or more levels of `if`/loop | Guard clauses |
| Fifty-plus lines doing several jobs | Split into functions named for each job |
| Nested ternary | `if`/`elif`, `match` or a lookup table |
| Flag parameters (`do_work(foo, True, False)`) | Separate functions or keyword-only options |
| Unreachable branches, unused names, commented-out code | Delete, after confirming nothing reaches it |
| Redundant cast or assertion | Remove it |
| A `get_` that mutates, an `is_` that returns a value | Rename to what it does |
| A comment that restates the code | Delete; keep comments that explain why |
| A list or dict built in a loop, `if c: return True else: return False` | A comprehension, `return c` |

Do not inline a helper that names a concept, merge simple functions into a complex one, or remove an abstraction that exists for testability. Flag judgment calls (state threaded through many layers, a possibly load-bearing abstraction) instead of changing them.

With `--report`, list each opportunity by file and line with its signal and proposed change, and stop.

## 4. Apply one change at a time

For each change: make it, run the tests that cover it (the full suite when unsure) and the repo's linters, then keep it or revert it. Never edit a test to make a simplification pass, and never batch untested changes. A change touching hundreds of lines is a codemod job (ast-grep `fix:`), not hand edits. If the user commits, simplifications go in their own `refactor(<scope>): ...` commits.

## 5. Compare before and after

Check the whole diff and `git diff --numstat`. Revert anything that is harder to follow or introduces a pattern the codebase does not use; a guard clause or split that adds a few lines for clarity stays. Stop and reconsider if error handling was weakened, a rename follows your taste rather than the repo's, or you kept an unused abstraction "for later".

## 6. Reply

A short list, empty lines left out:

- Scope.
- Net: `+<added> −<deleted>`.
- Changes: one line each with its signal ("`handle`: nested checks → guard clauses").
- Flagged, not changed: judgment calls and untested code left alone.
- Checks: the commands run and results; confirm no test was edited.

When the same signal keeps recurring and a check could catch it, suggest adding a check for it in one line.
