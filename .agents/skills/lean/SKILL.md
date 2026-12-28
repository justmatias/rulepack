---
name: lean
description: "Build the simplest solution or simplify an existing PR or work item against its requirements. Reuse first, implement and verify each cut, then revisit the whole diff until further cuts cost clarity, correctness or coverage. Use for /lean, minimal implementations, less code, YAGNI or over-engineering."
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

Aim for the smallest change a maintainer can understand and verify. Use line counts to spot cost. Never trade clarity for a smaller number. Respect requests for review only.

| Invocation | Push |
| --- | --- |
| `lean` (default) | Everything below |
| `lean lite` | Build what was asked, and name the smaller option in one line so the user can pick |
| `lean ultra` | Also question the request: before building, push back on any part the need does not justify, and propose the scope cut |

## 1. Read the scope

Read the request, relevant discussion and acceptance criteria. Separate required outcomes from suggested designs. Trace the affected callers, tests, fixtures and public contracts. For a bug, fix the shared cause wherever it occurs.

For an existing change, inspect the original behavior and the entire scoped diff. Record the starting additions and deletions for production and tests separately. Compare the working tree to the merge base with the target branch (HEAD only for uncommitted work) with `git diff --numstat <base>`. Include relevant untracked files separately and exclude unrelated edits. Keep that base fixed for the final comparison.

## 2. Size the risk

Ask what a wrong result costs, and who pays. Cheap and easy to undo: build the smallest version. Code that touches auth, payments, cryptography, secrets, migrations or personal data, or that ships in a public API, gets what was asked without shrinking: correct first, short second.

## 3. Pick the smallest candidate

Take the first rung that fully works:

1. **Does it need to exist?** Skip features, options and flexibility nobody asked for, and name them in one line. A vague request gets the smallest version that does the core job.
2. **Can existing code go instead?** Look for code the change makes unnecessary: a branch it covers, a helper it replaces, a workaround it obsoletes.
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

Challenge the approach before polishing individual lines. If an experiment can settle a choice, prototype the alternatives on the same representative inputs. Compare observable behavior, relevant measurements and code cost. Implement the simplest option the evidence supports within scope. Leave unresolved product choices to the user.

## 4. Write it

- No abstraction, wrapper, option, flag, config file, type conversion or "for later" code nobody asked for. Hardcode a value until it has a second use, and extract code for reuse only once a second caller exists.
- Keep values in the form the platform gives them. Keep the codebase's existing layers, interfaces and conventions.
- No error handling for a case that cannot happen, no logging nobody asked for, and no comment that restates the code. Comment only the why the code cannot show, in one line.
- Code you move or merge keeps its error handling and validation.
- A shortcut with a known limit gets one comment: `shortcut: <the limit>, <when to upgrade>`.
- New non-trivial logic (a branch, a loop, a parser, money or security) leaves one small test. Trivial changes need none.
- Extend or parametrize an existing test before adding one. Reuse its fixtures and setup.

**Short is not cryptic.** A line that needs decoding is not short. The repo's rules win over line count: when a rule asks for spelled-out names, a named local, a model instead of a tuple or a split function, follow it and count the lines it costs as necessary.

## 5. Simplify until the next cut has a cost

For each significant addition, identify the requirement, caller or concrete failure it serves. Remove speculative flexibility, duplicated decisions and needless intermediate forms. Collapse repeated test setup while keeping distinct cases and assertions visible.

Apply one coherent cut at a time. Check the affected behavior against the requirements and baseline, including relevant boundaries. Investigate failures before keeping a cut. Never weaken an assertion to make it pass.

Reread the full diff after each pass. Implement the next useful simplification yourself. Stop when further cuts would compromise a requirement, clarity, safety or meaningful coverage. Run the repo's relevant tests, lint and type checks on the final change.

Before replying, compare added test lines with changed source lines using `git diff --numstat`. Past twice the source and 60 lines, do another pass on the tests: merge cases, drop duplicated setup and remove tests that pin nothing a caller would notice. Changes that only add tests are exempt.

## Never cut

Validation at trust boundaries, error handling that prevents data loss, security, accessibility, the tests that pin behavior (including a failing test written first), and anything the user asked for. If the user asks for the larger version, build it.

## Reply

Summarize what went away, what complexity remains and why. For an existing change, compare production and test additions and deletions before and after against the same base. For new work, give the final counts. Pair each acceptance criterion with observed evidence, including relevant measurements, gaps and trade-offs.
