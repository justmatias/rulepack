# GitHub Actions

`rulepack init --ci github` writes this workflow (shortened here). The action runs full lint once on pushes and pull requests. Scan findings fail lint at every severity.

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
      - uses: justmatias/rulepack@v0.26.0
        with:
          mode: full
```

The default `mode` is `full`, and `both` is an alias for `full`. To scan only changed files, set `mode: changed` and check out with `fetch-depth: 0`. The `base-ref` input defaults to `origin/<the pull request's base branch>`. The action also accepts `rulepack-version` (default the action's own ref), `python-version`, and `working-directory`.

## Upload SARIF

Set `sarif-file` to also write the scan's native SARIF report (see [`--sarif`](reference.md#rulepack-lint)). Findings still fail the step, so upload with `if: ${{ !cancelled() }}`. The report contains source snippets of each finding. Run the action from the repo root so the report's paths match the checkout.

```yaml
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v7
      - uses: justmatias/rulepack@v0.26.0
        with:
          sarif-file: rulepack.sarif
      - uses: github/codeql-action/upload-sarif@v4
        if: ${{ !cancelled() }}
        with:
          sarif_file: rulepack.sarif
```

Uploading, filtering findings to the pull request and commenting are the workflow's job, not the action's.

On other CI providers, call the CLI directly.

```bash
uvx --from git+https://github.com/justmatias/rulepack@v0.26.0 rulepack lint
```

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

New rules can fail code the pull request didn't touch. To upgrade only some sources, set the action's `sources` input ([reference](reference.md#upgrade-action)).
