<div align="center">

# rulepack

**Run ast-grep checks from shared, versioned rule packs in any repo.**

[![PyPI](https://img.shields.io/pypi/v/rulepack)](https://pypi.org/project/rulepack/)
[![CI](https://github.com/justmatias/rulepack/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/justmatias/rulepack/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/justmatias/rulepack/blob/main/LICENSE)

[Documentation](https://rulepack.readthedocs.io/) · [Getting started](https://rulepack.readthedocs.io/en/latest/getting-started/) · [Reference](https://rulepack.readthedocs.io/en/latest/reference/) · [Changelog](https://github.com/justmatias/rulepack/blob/main/CHANGELOG.md)

</div>

## Why

Agents write more of the code now, and reviewing it means correcting the same preferences again and again: a naming habit, a test layout, an exception style. If an agent writes the code and you review it, it should write the code the way you would.

Prose rules in Markdown help, but an agent follows them only some of the time. rulepack turns those preferences into static, deterministic checks wherever a check can express them, so a broken rule fails the same way every time and the agent fixes it before you see the diff.

## Features

- **Shared packs.** Write checks once in a git repo or folder with a `packs.toml`, and select them from any repo.
- **Pinned.** `rulepack.lock` pins each source to a commit, so a check changes only when you upgrade it.
- **Runs everywhere.** The same checks run in `rulepack lint`, pre-commit, GitHub Actions and coding agent hooks.
- **Your own checks too.** Keep ast-grep rules that only one repo needs next to the packs.

## Quick start

Install with [uv](https://docs.astral.sh/uv/), then, from your repository root, point rulepack at a pack source and select its packs:

```bash
uv tool install rulepack
rulepack init --source NAME=URL@REF --pack NAME/PACK --pre-commit --ci github
pre-commit install
```

A source is any git repo or folder with a `packs.toml`, at a tag, branch or commit. In this example, replace the source URL, ref and pack names with ones offered by a pack source you trust:

```bash
rulepack init --source team=https://github.com/your-org/rules@v1.0.0 \
  --pack team/python-core --pack team/testing --pre-commit --ci github
```

`init` writes `.rulepack.toml`, pins the source in `rulepack.lock`, adds the pre-commit hooks and a GitHub Actions workflow, then runs `rulepack lint`. Commit the files it wrote. To see a source's packs before you choose, run `rulepack packs add --source NAME=URL@REF`.

No source yet? [Write a pack](https://rulepack.readthedocs.io/en/latest/writing-a-pack/) or keep [checks in your repo](https://rulepack.readthedocs.io/en/latest/own-checks/).

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](https://github.com/justmatias/rulepack/blob/main/.github/CONTRIBUTING.md) covers the setup, the checks to run and how a pull request title decides the release. Report security problems privately, as [SECURITY.md](https://github.com/justmatias/rulepack/blob/main/.github/SECURITY.md) describes, and follow the [Code of Conduct](https://github.com/justmatias/rulepack/blob/main/.github/CODE_OF_CONDUCT.md).

## License

MIT. See [LICENSE](https://github.com/justmatias/rulepack/blob/main/LICENSE).
