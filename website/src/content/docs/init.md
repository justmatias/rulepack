---
title: "Scaffold a repository"
---

`rulepack init` writes the files a repo needs to run rulepack. From the repo root:

```bash
rulepack init
```

With no options, `rulepack init` creates a comment-only `.rulepack.toml` at the Git root or in the current folder outside Git. It shows the plan and asks once before writing. Use `--yes` to accept or `--dry-run` to preview without writing.

Select packs in a second step with [`packs add`](/packs/):

```bash
rulepack packs add --source team=https://github.com/your-org/rules@v1.0.0 \
  team/python-core
```

Run `rulepack lint` separately. You can then configure [pre-commit](/pre-commit/) or [GitHub Actions](/github-action/). For Poe, add tasks that run the Rulepack commands you use.

## Flags

- `--local-checks` creates `lint/rules/.gitkeep` for [local checks](/own-checks/) when creating a new config. Existing layouts stay unchanged. Create `lint/rule-tests/` when you add tests.

The [`init` reference](/reference/#rulepack-init) has the details for each flag.
