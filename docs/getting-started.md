# Getting started

This guide adds shared packs to a repo and runs them on every commit through pre-commit and on every pull request in CI. The examples use the packs [mstack](https://github.com/justmatias/mstack) publishes; any repo or folder with a `packs.toml` works the same way.

## 1. Install

You need [`uv`](https://docs.astral.sh/uv/) and git.

```bash
uv tool install rulepack
rulepack version
```

Or run any command without installing, with `uvx rulepack <command>`.

## 2. See what a source offers

`packs add` with only `--source` lists a source's packs and their checks without writing anything:

```console
$ rulepack packs add --source mstack=https://github.com/justmatias/mstack@v8.6.0
mstack: https://github.com/justmatias/mstack@v8.6.0 (ac466cc60f8b8771b2cced0f6670799b56273a29)
  mstack/python-core: no-bare-except, no-isort-off, no-manual-init-boilerplate, ...
  mstack/testing: conftest-has-only-fixtures, no-bool-literal-assert, ...
```

`--source NAME=URL@REF` names the source and points at a git repo at a tag, branch or commit. The last `@` separates the URL and the ref.

## 3. Set up your repository

From the repo root, pick the packs you want:

```bash
rulepack init --source mstack=https://github.com/justmatias/mstack@v8.6.0 \
  --pack mstack/python-core --pack mstack/testing \
  --pre-commit --ci github
```

`init` shows what it will write and asks first. It creates `.rulepack.toml` with your selection, pins the source in `rulepack.lock`, adds the rulepack hooks to `.pre-commit-config.yaml`, writes `.github/workflows/rulepack.yml`, and then runs `rulepack lint` once. [Scaffold a repository](init.md) explains every file and flag.

## 4. Install the pre-commit hooks

```bash
uv tool install pre-commit   # if you don't have it
pre-commit install
```

From now on every commit scans its staged files. See [pre-commit](pre-commit.md) for what the hooks run.

## 5. Commit the setup

```bash
git add .rulepack.toml rulepack.lock .pre-commit-config.yaml .github/workflows/rulepack.yml
git commit -m "ci: run rulepack checks"
```

Always commit `.rulepack.toml` and `rulepack.lock` together. Once the workflow is on your default branch, every pull request runs the checks ([GitHub Actions](github-action.md)).

## Next steps

- Run `rulepack lint` any time to check the whole repo, and `rulepack test` after you change a check ([Run checks](lint.md)).
- Change the selection with `rulepack packs add mstack/<pack>` and `rulepack packs remove mstack/<pack>`. Both update the config and the lock.
- Turn off a check or lower its severity in [Configuration](configuration.md#override-a-check).
- Let your coding agent see findings as it edits with [agent hooks](agent-hooks.md).
- Keep checks that only this repo needs in [your own checks folder](own-checks.md).
