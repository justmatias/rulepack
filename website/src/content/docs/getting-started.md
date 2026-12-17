---
title: "Getting started"
---

Replace the example URL, ref and pack names with values from a source you trust.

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
$ rulepack packs add --source team=https://github.com/your-org/rules@v1.0.0
```

`--source NAME=URL@REF` names the source and points at a git repo at a tag, branch or commit. The last `@` separates the URL and the ref.

## 3. Set up your repository

From the repo root, pick the packs you want:

```bash
rulepack init --source team=https://github.com/your-org/rules@v1.0.0 \
  --pack team/python-core --pack team/testing
```

`init` shows what it will write and asks first. It creates `.rulepack.toml` with your selection and pins the source in `rulepack.lock`. See [Scaffold a repository](/init/) for details.

## 4. Check your project

```bash
rulepack lint
```

## 5. Commit the setup

```bash
git add .rulepack.toml rulepack.lock
git commit -m "ci: run rulepack checks"
```

Always commit `.rulepack.toml` and `rulepack.lock` together. You can now configure [pre-commit](/pre-commit/) and [GitHub Actions](/github-action/) separately.

## Next steps

- Run `rulepack lint` any time to check the whole repo, and `rulepack test` after you change a check ([Run checks](/lint/)).
- Change the selection with `rulepack packs add team/<pack>` and `rulepack packs remove team/<pack>`. Both update the config and the lock.
- Turn off a check or lower its severity in [Configuration](/configuration/#override-a-check).
- Let your coding agent see findings as it edits with [agent hooks](/agent-hooks/).
- Keep checks that only this repo needs in [your own checks folder](/own-checks/).
