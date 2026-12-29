---
title: "CI & pre-commit quick start"
description: "Run rulepack checks automatically on every commit and pull request."
---

Enforce the same [checks](/learn/checks-and-tests/#check) in GitHub Actions and pre-commit.

## GitHub Actions

Save as `.github/workflows/rulepack.yml`:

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
      - run: uvx --from git+https://github.com/justmatias/rulepack@v0.58.14 rulepack lint
```

## pre-commit

Add to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/justmatias/rulepack
    rev: v0.58.14
    hooks:
      - id: rulepack-lint
```

Then install the hook:

```bash
uv tool install pre-commit
pre-commit install
```

## Next steps

- Automate pack upgrades on pull requests in [Run in GitHub Actions](/guides/run-in-github-actions/#automate-upgrades).
- Configure hook stages in [Run in pre-commit](/guides/run-in-pre-commit/).
- See [`rulepack lint`](/reference/#rulepack-lint) and [pre-commit hooks](/reference/#pre-commit-hooks).
