---
title: "Scanning and overrides"
description: "How rulepack scans files, excludes paths, overrides pack checks, and suppresses individual findings."
---

## The problem

A shared [pack](/learn/packs-and-sources/#pack) covers 95% of your codebase, but one repository has generated migrations that shouldn't be scanned, one check that should be turned off temporarily, or a single line that legitimately needs an exception.

## Scan

A **scan** runs `ast-grep scan` with your local [checks](/learn/checks-and-tests/#check) and selected packs. Findings fail [`rulepack lint`](/reference/#rulepack-lint) at every enabled severity.

- **Full repo**: `rulepack lint` scans the entire project directory (hidden folders included), respecting `.gitignore` and `[scan].exclude`.
- **Changed files**: `rulepack lint --changed` scans only files changed against the default branch (the first of `origin/HEAD`, `origin/main`, `main`, `origin/master` and `master` that exists, or `--base-ref REF`).
- **Explicit files**: `rulepack lint src/app.py tests/test_app.py` scans specific paths (put `--` before paths starting with `-`).

### Changed lines

In a codebase with old violations, `rulepack lint --changed --changed-lines` reports only the findings on lines you changed since the merge base. For example, with a local `no-print` check, a branch that appends a second `print` call to a committed `app.py`:

```console
$ rulepack lint --changed --changed-lines
app.py:3:1: error[no-print]: Use logging instead of print()
```

The `print` call already on line 1 is not reported, and the command exits 1 only because of the new one. An edit can also cause a finding on a line it did not touch, such as an import that is now unused. `--changed-lines` omits it, so run `rulepack lint` without the flag to see every finding. See [Changed lines in `rulepack lint`](/reference/#rulepack-lint) for renamed files, deletions and output.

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

## Inline exceptions

Silence one finding with an ast-grep ignore comment on the line directly above it. Given a `no-print` check on `src/app.py`:

```python
print("debug")
```

Running `rulepack lint` fails with `error[no-print]`:

```console
$ rulepack lint
lint: running scan
error[no-print]: Use logging instead of print.
  ┌─ src/app.py:1:1
  │
1 │ print("debug")
  │ ^^^^^^^^^^^^^^

Error: 1 error(s) found in code.
Help: Scan succeeded and found error level diagnostics in the codebase.

lint: scan FAILED
```

Adding `# ast-grep-ignore: no-print` directly above the line silences that finding:

```python
# ast-grep-ignore: no-print
print("debug")
```

```console
$ rulepack lint
lint: running scan
lint: scan OK
```

Always name the rule ID. A bare `# ast-grep-ignore` hides every rule on the next line, whereas naming `no-print` lets any other rule matching the same line keep reporting:

```python
# ast-grep-ignore: no-print
print(eval(raw))
```

```console
$ rulepack lint
lint: running scan
error[no-eval]: Do not use eval.
  ┌─ src/app.py:2:7
  │
2 │ print(eval(raw))
  │       ^^^^^^^^^

Error: 1 error(s) found in code.
Help: Scan succeeded and found error level diagnostics in the codebase.

lint: scan FAILED
```

Remove the comment once the code is fixed. A directive that no longer suppresses any finding fails `rulepack lint` with `help[unused-suppression]`:

```python
# ast-grep-ignore: no-print
logger.debug("debug")
```

```console
$ rulepack lint
lint: running scan
src/app.py
help[unused-suppression]: Unused 'ast-grep-ignore' directive.
@@ -0,2 +0,2 @@
1  │-# ast-grep-ignore: no-print
  1│+
2 2│ logger.debug("debug")
lint: scan FAILED
```

See the [ast-grep suppression reference](https://ast-grep.github.io/guide/project/severity.html) for other languages' comment syntax, comma-separated rule IDs, and file-level suppression.

## Choosing an exception

- **Inline `# ast-grep-ignore: <rule-id>`**: one justified occurrence of a check that should stay enforced everywhere else in the repository.
- **`[pack_overrides]`**: disabling a pack check across the whole repository, or lowering its severity (for example, from `error` to `warning` to defer it from `post-edit` to `stop` in agent hooks).
- **`[scan].exclude`**: skipping files or directories that no check should scan, such as generated migrations or intentionally invalid test fixtures.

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
