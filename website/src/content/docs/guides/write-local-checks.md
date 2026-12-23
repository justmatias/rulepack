---
title: "Write checks for your repo"
description: "Add a repository-local ast-grep check, write its rule test, and verify it with rulepack."
---

Add a repo-local [check](/learn/checks-and-tests/#check) in `lint/rules/`, verify it with a [rule test](/learn/checks-and-tests/#rule-test), and confirm it loads in [`rulepack lint`](/reference/#rulepack-lint).

**Assumes:** [Checks and rule tests](/learn/checks-and-tests/).

## 1. Create the check

Save the rule as `lint/rules/no-print.yml`:

```yaml
id: no-print
language: python
severity: error
message: Use logging instead of print.
rule:
  pattern: print($$$ARGS)
```

## 2. Add a rule test

Save `lint/rule-tests/no-print-test.yml` with the same `id`:

```yaml
id: no-print
valid:
  - logger.info("ready")
invalid:
  - print("ready")
```

## 3. Test and scan

```bash
rulepack test
rulepack config --rules
rulepack lint
```

[`rulepack test`](/reference/#rulepack-test) runs only your own rule tests, with the `ast-grep` that ships with rulepack.

If you keep intentionally invalid fixture files in your repo, exclude them via `[scan].exclude` ([Scanning and overrides](/learn/scanning-and-overrides/#exclusions)). When another repo needs the same checks, follow [Write and publish a pack](/guides/publish-a-pack/).
