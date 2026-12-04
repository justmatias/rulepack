# Scaffold a repository

See [Getting started](index.md#set-up-your-repository) for a complete setup command.

`--source NAME=URL@REF` names a pack source, a git repo at a tag, branch or commit (the last `@` separates the URL and the ref). Repeat it for more sources. `init` shows the plan and asks before it writes (`--yes` skips the question, `--dry-run` writes nothing). It creates missing files and can extend existing configuration. Rerunning the same setup leaves it in place. It writes:

| File | What it holds |
| --- | --- |
| `.rulepack.toml` | The config: an empty `packs` list and a `[sources.mstack]` table. |
| `rulepack.lock` | The commit each git source's ref resolved to. `init` fetches it into the cache. |
| `.pre-commit-config.yaml` | The rulepack hooks, pinned to the installed version. An existing file gets a new entry in `repos:`. |
| `.github/workflows/rulepack.yml` | A workflow that runs the rulepack action on pushes to `main` and on pull requests. |

Two more flags:

- `--checks-dir lint` also creates empty `lint/rules/` and `lint/rule-tests/`, for checks the repo keeps itself. They run next to the packs' checks, and a local check replaces a pack check with the same ID. Without the flag, `init` at a terminal asks whether to keep the repo's own checks in `lint/`.
- `--poe` adds `lint-rules` and `lint-rules-changed` [poe](https://poethepoet.natn.io/) tasks, to `pyproject.toml` or, without one, `poe_tasks.toml`.

## Run on every commit with pre-commit

`rulepack init --pre-commit` adds this entry. pre-commit installs rulepack at that tag in its own environment, so the repo needs nothing else:

```yaml
repos:
  - repo: https://github.com/justmatias/rulepack
    rev: v0.22.0   # a release tag; init writes the installed version
    hooks:
      - id: rulepack-lint    # ast-grep scan of the staged files; warnings fail too
      - id: rulepack-rules   # the rule tests, when a YAML file changes
```

Then install pre-commit, if you don't have it, and the hooks:

```bash
uv tool install pre-commit
pre-commit install
```

rulepack ships no commit-msg hook. Its hooks declare no stage, so they run at every stage you install: if you also install commit-msg hooks, add `default_stages: [pre-commit]` at the top of the config so they run only at the pre-commit stage. The first run fetches the locked commits into the cache, so it needs network access once.
