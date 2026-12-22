---
title: "pre-commit"
---

Add the following hooks to the `repos` list in `.pre-commit-config.yaml`. pre-commit installs rulepack at that tag in its own environment, so the repo needs nothing else:

```yaml
repos:
  - repo: https://github.com/justmatias/rulepack
    rev: v0.50.1
    hooks:
      - id: rulepack-lint    # ast-grep scan of the staged files; warnings fail too
```

Then install pre-commit, if you don't have it, and the hooks:

```bash
uv tool install pre-commit
pre-commit install
```

| Hook | Runs | When |
| --- | --- | --- |
| `rulepack-lint` | `rulepack lint --` followed by the staged paths | every commit |

The first run fetches the locked commits into the cache, so it needs network access once.

## Other hook stages

rulepack ships no commit-msg hook. Its hooks declare no stage, so they run at every stage you install. If you also install commit-msg hooks, add `default_stages: [pre-commit]` at the top of the config so they run only at the pre-commit stage.
