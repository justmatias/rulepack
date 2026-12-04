# rulepack

Run ast-grep checks from shared, versioned rule packs in any repo.

## Why

Agents write more of the code now, and reviewing it means correcting the same preferences again and again: a naming habit, a test layout, an exception style. If an agent writes the code and you review it, it should write the code the way you would.

Prose rules in Markdown help, but an agent follows them only some of the time. rulepack turns those preferences into static, deterministic checks wherever a check can express them, so a broken rule fails the same way every time and the agent fixes it before you see the diff. Packs make the rules portable: write the checks once in a source repo, version them, and select them from any repo. Each repo pins the commit it runs in a lockfile, so a check changes only when the repo updates the pin.

## Quick start

With [uv](https://docs.astral.sh/uv/) and git installed, run these commands from your repository root.

```bash
uv tool install rulepack
rulepack init --source mstack=https://github.com/justmatias/mstack@v8.6.0 \
  --pack mstack/python-core --pack mstack/testing \
  --pre-commit --ci github
pre-commit install
```

`init` writes the config, pins the source in `rulepack.lock`, adds the pre-commit hooks and a GitHub Actions workflow, then runs `rulepack lint`. Commit the files it wrote. To see every pack a source offers first, run `rulepack packs add --source mstack=https://github.com/justmatias/mstack@v8.6.0`.

The [documentation](https://rulepack.readthedocs.io/) covers setup, configuration, your own checks, pack authoring, CI and agent hooks. The [CLI reference](docs/reference.md) is also available in this repository.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](.github/CONTRIBUTING.md) covers the setup, the checks to run and how a pull request title decides the release. Report security problems privately, as [SECURITY.md](.github/SECURITY.md) describes, and follow the [Code of Conduct](.github/CODE_OF_CONDUCT.md).

## License

MIT. See [LICENSE](LICENSE).
