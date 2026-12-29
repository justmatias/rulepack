---
title: "Run in GitHub Actions"
description: "Run rulepack lint in CI and automatically upgrade pinned packs on pull requests."
---

Enforce [checks](/learn/checks-and-tests/#check) on every pull request and optionally auto-upgrade pinned [sources](/learn/packs-and-sources/#source).

**Assumes:** [Packs, sources, and locks](/learn/packs-and-sources/), [Scanning and overrides](/learn/scanning-and-overrides/).

## 1. Lint on push and pull request

Save `.github/workflows/rulepack.yml`:

```yaml
on:
  push:
    branches: ["main"]
  pull_request:

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - run: uvx --from git+https://github.com/justmatias/rulepack@v0.58.12 rulepack lint
```

To scan only files changed by a pull request, check out with `fetch-depth: 0` and pass `--changed --base-ref origin/${{ github.base_ref }}` ([`rulepack lint`](/reference/#rulepack-lint)).

## Automate upgrades

Save `.github/workflows/upgrade-rules.yml` to run [`rulepack packs upgrade`](/reference/#upgrading-sources) on pull requests using the [Upgrade action](/reference/#upgrade-action):

```yaml
name: Upgrade rules
on:
  pull_request:

jobs:
  upgrade:
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7
        with:
          ref: ${{ github.head_ref }}
          token: ${{ secrets.GH_TOKEN }}
      - uses: justmatias/rulepack/.github/actions/upgrade@v0
```

Use a fine-grained `GH_TOKEN` with `contents: write` rather than `GITHUB_TOKEN`, so the pushed commit triggers CI checks.
