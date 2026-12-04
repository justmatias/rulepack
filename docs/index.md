# Getting started

This guide adds shared packs to a repo, runs them on every commit through pre-commit and on every pull request in CI. The examples use the packs [mstack](https://github.com/justmatias/mstack) publishes; any repo or folder with a `packs.toml` works the same way.

## Install

You need [`uv`](https://docs.astral.sh/uv/) and git.

```bash
uv tool install rulepack
rulepack --version
```

Or run any command without installing, with `uvx rulepack <command>`.

## Set up your repository

From the repo root:

```bash
rulepack init --source mstack=https://github.com/justmatias/mstack@v8.6.0 --pre-commit --ci github
```

## Choose packs and run lint

List what the sources offer:

```console
$ rulepack packs list
mstack: https://github.com/justmatias/mstack@v8.6.0 (ac466cc60f8b8771b2cced0f6670799b56273a29)
  mstack/python-core: no-bare-except, no-isort-off, no-manual-init-boilerplate, ...
  mstack/testing: conftest-has-only-fixtures, no-broad-pytest-raises, ...
```

Select packs as `<source>/<pack>` in `.rulepack.toml`:

```toml
packs = ["mstack/python-core", "mstack/testing"]

[sources.mstack]
git = "https://github.com/justmatias/mstack"
ref = "v8.6.0"
```

Then run every check on the whole repo:

```bash
rulepack lint
```

Commit `.rulepack.toml` and `rulepack.lock` together. Use the [scaffolding guide](init.md) to install the pre-commit hooks.
