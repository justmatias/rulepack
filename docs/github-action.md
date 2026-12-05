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
      - uses: justmatias/rulepack@v0.24.0
        with:
          mode: full
```

The default `mode` is `full`, and `both` is an alias for `full`. To scan only changed files, set `mode: changed` and check out with `fetch-depth: 0`. The `base-ref` input defaults to `origin/<the pull request's base branch>`. The action also accepts `rulepack-version` (default the action's own ref), `python-version`, and `working-directory`.

On other CI providers, call the CLI directly.

```bash
uvx --from git+https://github.com/justmatias/rulepack@v0.24.0 rulepack lint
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
