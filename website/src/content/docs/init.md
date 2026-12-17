---
title: "Scaffold a repository"
---

`rulepack init` writes the files a repo needs to run rulepack. From the repo root, replace the example source URL, ref and pack name with ones offered by a pack source you trust:

```bash
rulepack init --source team=https://github.com/your-org/rules@v1.0.0 \
  --pack team/python-core
```

With no options, `rulepack init` creates a comment-only `.rulepack.toml` at the Git root or in the current folder outside Git. It shows the plan and asks once before writing. Use `--yes` to accept or `--dry-run` to preview without writing.

Run `rulepack lint` separately. You can then configure [pre-commit](/pre-commit/) or [GitHub Actions](/github-action/). For Poe, add tasks that run the Rulepack commands you use.

## Flags

- `--source NAME=URL@REF` declares a git source and pins its commit in `rulepack.lock`. Repeat it for more sources. The last `@` separates the URL and the ref.
- `--pack SOURCE/PACK` selects a pack. Repeat it for more packs. In a repo that already has a `.rulepack.toml`, it adds the pack to the existing selection, like `rulepack packs add`.
- `--checks-dir lint` sets `checks_dir` and creates `lint/rules/.gitkeep` for [local checks](/own-checks/) when creating a new config. Existing layouts stay unchanged. Create `lint/rule-tests/` when you add tests.

With `--pack`, `init` checks the sources of both existing and requested packs before writing any files. A missing source or a `--source` that conflicts with the config causes exit code 2, including on `--dry-run`. A dry run never fetches sources.

The [`init` reference](/reference/#rulepack-init) has the details for each flag.
