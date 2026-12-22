---
title: "Scanning and overrides"
description: "How rulepack scans files, excludes paths, and lets repositories override pack checks."
---

## The problem

A shared [pack](/learn/packs-and-sources/#pack) covers 95% of your codebase, but one repository has generated migrations that shouldn't be scanned, or one check that should be turned off temporarily.

## Scan

A **scan** runs `ast-grep scan` with your local [checks](/learn/checks-and-tests/#check) and selected packs. Findings fail [`rulepack lint`](/reference/#rulepack-lint) at every enabled severity.

- **Full repo**: `rulepack lint` scans the entire project directory (hidden folders included), respecting `.gitignore` and `[scan].exclude`.
- **Changed files**: `rulepack lint --changed` scans only files changed against the default branch (`origin/HEAD`, falling back to `origin/main`, then `main`, or `--base-ref REF`).
- **Explicit files**: `rulepack lint src/app.py tests/test_app.py` scans specific paths (put `--` before paths starting with `-`).

Targeted scans (`--changed`, explicit files, and [agent hooks](/learn/agent-hooks/#agent-hook)) keep only files that at least one loaded rule applies to, so editing Markdown does not trigger a Python-only scan.

## Exclusions

Skip generated files or invalid test fixtures with `[scan].exclude` in `.rulepack.toml`:

```toml
[scan]
exclude = ["migrations/**", "tests/fixtures/invalid/**"]
```

Exclusions are case-sensitive globs relative to `.rulepack.toml` using `/` separators. See [Exclusions in `rulepack lint`](/reference/#rulepack-lint) for exact glob semantics.

## Override

An **override** disables a pack check or changes its severity in `.rulepack.toml` without leaving the pack:

```toml
[pack_overrides]
disable = ["no-module-docstring"]
severity = { no-sleep-in-tests = "warning" }
```

Naming a check that no selected pack defines is an error. Lowering a check to `warning` keeps it visible and defers it from `post-edit` to `stop` in agent hooks, while `rulepack lint` still fails on every enabled severity.

## Inspecting resolved rules

Run [`rulepack config --rules`](/reference/#commands) to see every active and inactive rule, its origin (`lint/rules/...` or `source/pack@commit`), and its effective severity:

```console
$ rulepack config --rules
no-module-docstring [team/python-core@<commit>]  disabled by pack_overrides.disable
no-print [lint/rules/no-print.yml]  error
no-sleep-in-tests [team/testing@<commit>]  warning
```

## What this unlocks

Now that you know how scans and overrides work, wire them directly into your coding agent in [Agent hooks](/learn/agent-hooks/).
