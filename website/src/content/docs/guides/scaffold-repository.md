---
title: "Scaffold a repository"
description: "Initialize .rulepack.toml and optional local checks in an existing repository."
---

Create `.rulepack.toml` (and optionally `lint/rules/`) in a repository and lock your first [pack](/learn/packs-and-sources/#pack).

**Assumes:** [Packs, sources, and locks](/learn/packs-and-sources/).

## 1. Initialize the configuration

From the repository root, run [`rulepack init`](/reference/#rulepack-init):

```bash
rulepack init
```

Pass `--local-checks` to also create `lint/rules/.gitkeep` for repo-local [checks](/learn/checks-and-tests/#check). Use `--dry-run` to preview or `--yes` to accept without prompting.

## 2. Select packs and lock sources

Add a [source](/learn/packs-and-sources/#source) and select packs with [`rulepack packs add`](/reference/#commands):

```bash
rulepack packs add --source team=https://github.com/your-org/rules@v1.0.0 \
  team/python-core
```

## 3. Run your first scan

```bash
rulepack lint
```

See [`rulepack lint`](/reference/#rulepack-lint) for flags and exit codes.
