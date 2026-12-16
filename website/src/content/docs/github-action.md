---
title: "GitHub Actions"
---

`rulepack init --ci github` writes this workflow (shortened here). It runs full lint, then tests the checks, on pushes and pull requests. Scan findings fail lint at every severity.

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
      - run: uvx --from git+https://github.com/justmatias/rulepack@v0.36.0 rulepack lint
      - run: uvx --from git+https://github.com/justmatias/rulepack@v0.36.0 rulepack test
```

The same `uvx` command works on any CI provider. To scan only the files a pull request changed, check out with `fetch-depth: 0` and add `--changed --base-ref origin/${{ github.base_ref }}` ([`rulepack lint`](/reference/#rulepack-lint)).

## Upload SARIF

Add `--sarif rulepack.sarif` to also write the scan's native SARIF report. Findings still fail the step, so upload with `if: ${{ !cancelled() }}`. The report contains source snippets of each finding. Run lint from the repo root so the report's paths match the checkout.

```yaml
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - run: uvx --from git+https://github.com/justmatias/rulepack@v0.36.0 rulepack lint --sarif rulepack.sarif
      - uses: github/codeql-action/upload-sarif@v4
        if: ${{ !cancelled() }}
        with:
          sarif_file: rulepack.sarif
```

Uploading, filtering findings to the pull request and commenting are the workflow's job, not rulepack's.

## Automate upgrades

The upgrade action runs `rulepack packs upgrade` on every pull request. When a source has something newer, it commits the upgrade to the pull request's branch and lists the rule changes in the commit message. Add this as `.github/workflows/upgrade-rules.yml`:

```yaml
name: Upgrade rules
on:
  pull_request:

jobs:
  upgrade:
    # The action can't push to a fork.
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

`GH_TOKEN` is a fine-grained token with write access to the repo's contents. Don't use `GITHUB_TOKEN`: its push doesn't start CI, so the upgraded code goes unchecked. For Dependabot pull requests, add the token as a Dependabot secret too.

New rules can fail code the pull request didn't touch. To upgrade only some sources, set the action's `sources` input ([reference](/reference/#upgrade-action)).
