---
title: "Scaffold a repository"
---

`rulepack init` writes the files a repo needs to run rulepack. From the repo root, replace the example source URL, ref and pack name with ones offered by a pack source you trust:

```bash
rulepack init --source team=https://github.com/your-org/rules@v1.0.0 \
  --pack team/python-core --pre-commit --ci github
```

`init` shows the plan and asks before it writes (`--yes` skips the question, `--dry-run` writes nothing). It creates missing files, appends its entries to an existing pre-commit config or poe tasks, and leaves every other existing file alone, so rerunning the same command changes nothing. After writing, it runs `rulepack lint` on the new layout.

| File | Written by | What it holds |
| --- | --- | --- |
| `.rulepack.toml` | always | The config: the sources from `--source` and the packs from `--pack`. |
| `rulepack.lock` | `--source`, `--pack` | The commit each git source's ref resolved to. `init` fetches it into the cache. |
| `.pre-commit-config.yaml` | `--pre-commit` | The rulepack hooks, pinned to the installed version ([pre-commit](/pre-commit/)). An existing file gets a new entry in `repos:`. |
| `.github/workflows/rulepack.yml` | `--ci github` | A workflow that runs `rulepack lint` and `rulepack test` on pushes to `main` and on pull requests ([GitHub Actions](/github-action/)). |

## Flags

- `--source NAME=URL@REF` declares a git source. Repeat it for more sources. The last `@` separates the URL and the ref.
- `--pack SOURCE/PACK` selects a pack. Repeat it for more packs. In a repo that already has a `.rulepack.toml`, it adds the pack to the existing selection, like `rulepack packs add`.
- `--checks-dir lint` also creates empty `lint/rules/` and `lint/rule-tests/` for [checks the repo keeps itself](/own-checks/). Without the flag, `init` at a terminal asks whether to keep them in `lint/`.
- `--poe` adds `lint-rules` and `lint-rules-changed` [poe](https://poethepoet.natn.io/) tasks to `pyproject.toml` or, without one, to `poe_tasks.toml`.

With `--pack`, `init` checks the sources of both existing and requested packs before writing any files. A missing source or a `--source` that conflicts with the config causes exit code 2, including on `--dry-run`. A dry run never fetches sources.

The [`init` reference](/reference/#rulepack-init) has the details for each flag.
