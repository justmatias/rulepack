---
title: "Run in pre-commit"
description: "Run rulepack lint on staged files before every commit."
---

Run [`rulepack lint`](/reference/#rulepack-lint) on staged files on every commit using `pre-commit`.

**Assumes:** [Scanning and overrides](/learn/scanning-and-overrides/).

## 1. Add the hook

Add `rulepack-lint` to `.pre-commit-config.yaml`:

```yaml
default_stages: [pre-commit]

repos:
  - repo: https://github.com/justmatias/rulepack
    rev: v0.58.16
    hooks:
      - id: rulepack-lint
```

Setting `default_stages: [pre-commit]` keeps `rulepack-lint` out of `commit-msg` or other stages you install.

## 2. Install the hook

```bash
uv tool install pre-commit
pre-commit install
```

The first run fetches locked commits into the local cache; subsequent runs work offline. See [pre-commit hooks reference](/reference/#pre-commit-hooks).
