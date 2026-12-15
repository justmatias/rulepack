---
title: "pre-commit"
---

`rulepack init --pre-commit` adds this entry to `.pre-commit-config.yaml`, or appends it to `repos:` in an existing file. pre-commit installs rulepack at that tag in its own environment, so the repo needs nothing else:

```yaml
repos:
  - repo: https://github.com/justmatias/rulepack
    rev: v0.32.1   # a release tag; init writes the installed version
    hooks:
      - id: rulepack-lint    # ast-grep scan of the staged files; warnings fail too
      - id: rulepack-rules   # rulepack test, when a rule, config or lock changes
```

Then install pre-commit, if you don't have it, and the hooks:

```bash
uv tool install pre-commit
pre-commit install
```

| Hook | Runs | When |
| --- | --- | --- |
| `rulepack-lint` | `rulepack lint --files` on the staged files | every commit |
| `rulepack-rules` | `rulepack test` | a staged YAML or TOML file, or `rulepack.lock` |

The first run fetches the locked commits into the cache, so it needs network access once.

## Other hook stages

rulepack ships no commit-msg hook. Its hooks declare no stage, so they run at every stage you install. If you also install commit-msg hooks, add `default_stages: [pre-commit]` at the top of the config so they run only at the pre-commit stage.
