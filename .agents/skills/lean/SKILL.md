---
name: lean
description: "Solve the task with the fewest lines that fully work: walk a reuse ladder before writing, compare the net line cost of candidate solutions, delete what the change makes unnecessary, shrink the diff before finishing, and report the net line count. Never cuts validation at trust boundaries, data-loss handling, security or tests. Use on any coding task (writing, fixing, refactoring, choosing or vetting a dependency), for /lean, lean, minimal solution, simplest solution, less code, yagni, or when the user complains about over-engineering or bloat."
license: MIT
metadata:
  adapted-from: "skills/ponytail in DietrichGebert/ponytail (https://github.com/DietrichGebert/ponytail/tree/ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10/skills/ponytail). Thanks to DietrichGebert for the original."
  upstream-commit: "ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10"
  upstream-license: "MIT, Copyright (c) 2026 DietrichGebert, https://github.com/DietrichGebert/ponytail/blob/ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10/LICENSE"
  adapted-from-yagni: "yagni in spizganed/skills (https://github.com/spizganed/skills/tree/6b4e91dda26aadb9ec5d559a4bbc54e39cd1ade3/yagni). Thanks to spizganed for the original."
  upstream-commit-yagni: "6b4e91dda26aadb9ec5d559a4bbc54e39cd1ade3"
  upstream-license-yagni: "MIT, Copyright (c) 2026 spizganed, https://github.com/spizganed/skills/blob/6b4e91dda26aadb9ec5d559a4bbc54e39cd1ade3/LICENSE"
  adapted-from-minimalist: "engineering/minimalist in alirezarezvani/claude-skills (https://github.com/alirezarezvani/claude-skills/tree/40b19f35dbeb989f87fae219f700cbc7af635a61/engineering/minimalist). Thanks to Alireza Rezvani for the original."
  upstream-commit-minimalist: "40b19f35dbeb989f87fae219f700cbc7af635a61"
  upstream-license-minimalist: "MIT, Copyright (c) 2025 Alireza Rezvani, https://github.com/alirezarezvani/claude-skills/blob/40b19f35dbeb989f87fae219f700cbc7af635a61/LICENSE"
---

# Lean

The best code is the code never written. Solve the whole task with the fewest lines that fully work. The score is the net line change (lines added minus lines deleted); the limits are correctness, the repo's rules and the never-cut list below. Be lazy about the solution, never about the change: every caller, test and fixture the change breaks is part of it.

| Invocation | Push |
| --- | --- |
| `lean` (default) | Everything below |
| `lean lite` | Build what was asked, and name the smaller option in one line so the user can pick |
| `lean ultra` | Also question the request: before building, push back on any part the need does not justify, and propose the scope cut |

## 1. Read the scope

Read the task and the code it touches, and trace the real flow. List every place the change must reach: callers, tests, fixtures, config, exports. For a bug fix, grep every caller of the function you touch and fix the root cause once, in the shared code. The smallest change in the wrong place is a second bug.

## 2. Size the risk

Ask what a wrong result costs, and who pays. Cheap and easy to undo: build the smallest version. Code that touches auth, payments, cryptography, secrets, migrations or personal data, or that ships in a public API, gets what was asked without shrinking: correct first, short second.

## 3. Pick the smallest candidate

Take the first rung that fully works:

1. **Does it need to exist?** Skip features, options and flexibility nobody asked for, and name them in one line. A vague request gets the smallest version that does the core job.
2. **Can existing code go instead?** Look for code the change makes unnecessary: a branch it covers, a helper it replaces, a workaround it obsoletes. A diff that deletes more than it adds is the best outcome.
3. **Is it already in the codebase?** A helper, component or pattern: use it the way the surrounding code does.
4. **Standard library or platform?** Use it, unless the project has its own. A house component beats a native one.
5. **An installed dependency?** Use it.
6. **One line a reader gets at a glance?** One line.
7. **A well-known open-source package?** Before hand-writing a self-contained capability, such as a parser or a protocol client, weigh one. Never add a dependency for a few lines.
   - **Health:** adoption (GitHub stars, dependents) and maintenance. An archived or deprecated package, or one whose issues go unanswered, is unavailable.
   - **Fit:** a compatible license, few transitive dependencies, the project's runtime versions, and the change's edge cases, probed in isolation.
   - **Payoff:** the lines and tests you would otherwise write or could delete, against the adapter it needs.
   - **Decide:** adopt it when all three hold. Either way, say in one line which package you weighed and why.
8. **Otherwise**, the minimum code that works.

When more than one candidate fully works, sketch each in a sentence with its estimated net lines, and take the smallest one that is correct on edge cases.

## 4. Write it

- No abstraction, wrapper, option, flag, config file, type conversion or "for later" code nobody asked for. Hardcode a value until it has a second use, and extract code for reuse only once a second caller exists.
- Keep values in the form the platform gives them. Keep the codebase's existing layers, interfaces and conventions.
- No error handling for a case that cannot happen, no logging nobody asked for, and no comment that restates the code. Comment only the why the code cannot show, in one line.
- Code you move or merge keeps its error handling and validation.
- A shortcut with a known limit gets one comment: `shortcut: <the limit>, <when to upgrade>`.
- New non-trivial logic (a branch, a loop, a parser, money or security) leaves one small test. Trivial changes need none.

**Short is not cryptic.** A line that needs decoding is not short. The repo's rules win over line count: when a rule asks for spelled-out names, a named local, a model instead of a tuple or a split function, follow it and count the lines it costs as necessary.

## 5. Shrink before finishing

Mark new files with `git add -N <file>` so the diff includes them, then read your own diff (`git diff HEAD`) line by line, and ask of each added line: can it go without changing behavior or breaking a test? Delete each one that can, merge what repeats, and inline any wrapper with one caller you introduced, unless its name explains a concept. Then run the tests and linters the repo names (`AGENTS.md` and `.github/CONTRIBUTING.md`, which name `uv run poe lint` and `uv run poe test`). A failure means the deletion was wrong: restore it, never edit a test to fit.

## Never cut

Validation at trust boundaries, error handling that prevents data loss, security, accessibility, the tests that pin behavior (including a failing test written first), and anything the user asked for. If the user asks for the larger version, build it.

## Reply

End with at most three lines, added to the reply format of any other skill that is running:

- **Net:** `+<added> −<deleted>` from `git diff HEAD --numstat`, new files included.
- **Skipped:** what you chose not to build, and when it becomes worth adding.
- **Risk:** what you did not check, if anything.

To make code that already works smaller without changing what it does, use [lean-review](../lean-review/SKILL.md).
