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

Pass `--local-checks` to also create `lint/rules/.gitkeep` for repo-local [checks](/learn/checks-and-tests/#check). `init` writes missing files directly and skips existing ones. When a `.rulepack.toml` already exists, it writes nothing, so `--local-checks` only applies on first setup.

## 2. Select packs and lock sources

Declare a [source](/learn/packs-and-sources/#source) and select packs in `.rulepack.toml`:

```toml
packs = ["team/python-core"]

[sources.team]
git = "https://github.com/your-org/rules"
ref = "v1.0.0"
```

Then pin the source in `rulepack.lock` with [`rulepack packs lock`](/reference/#commands):

```bash
rulepack packs lock
```

## 3. Run your first scan

```bash
rulepack lint
```

See [`rulepack lint`](/reference/#rulepack-lint) for flags and exit codes.
