# Contributing to rulepack

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

- **Bugs and ideas.** Open an [issue](https://github.com/justmatias/rulepack/issues/new/choose). For a larger change, open one before you write the code, so we can agree on the shape first.
- **Security problems.** Don't open a public issue. Follow [SECURITY.md](SECURITY.md).
- **Conduct.** Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

You need [`uv`](https://docs.astral.sh/uv/) and Git.

```bash
git clone https://github.com/justmatias/rulepack
cd rulepack
uv sync                     # dev dependencies
uv run pre-commit install   # installs the pre-commit and commit-msg hooks
```

## Make a change

See [the architecture guide](../ARCHITECTURE.md) for where to put a command, feature or test.
Coding agents should also read [AGENTS.md](../AGENTS.md) for the rules a check cannot enforce.

1. Branch from `main` as `type/short-description`, for example `fix/changed-scan-base-ref`. The hooks refuse commits to `main`.
2. Keep each pull request to one logical change, with tests for the behavior it adds or fixes.
3. Before you push, run both and fix everything they report:

   ```bash
   uv run poe lint   # every pre-commit hook on every file
   uv run poe test   # pytest with coverage (100% minimum)
   ```

4. Open the pull request and fill in the template.

Run `uv run pytest -m slow` to build the wheel and test the installed CLI in a
clean consumer project. CI runs this check on Python 3.12 on pull requests and
pushes to `main`. The `versioning` job waits for it before creating a release tag.

## Static analysis in CI

The required **Lint (Python 3.12)** check fails when more than 3% of the Python
lines scanned in `rulepack/` are duplicated. To run it locally, use Node.js with npm
and run
`npx --yes jscpd@5.4.3 --format python --threshold 3 --fail-on-empty rulepack`.
Ruff checks cyclomatic complexity (maximum 10) and suggests simplifications
with its Refurb rules. Pylint also checks complexity. When Python files,
`pyproject.toml` or `uv.lock` change, pre-commit runs deptry across the project
to check imports against declared dependencies.

The Rulepack lint job also publishes validated SARIF to GitHub code scanning,
including when findings fail lint. GitHub runs CodeQL separately.

## Documentation

Edit the Starlight guides in `website/src/content/docs/`. See the
[website setup](../website/README.md) for local previews and the build checks.

## Commits and pull request titles

Commit subjects and pull request titles follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope)!: summary`, in the imperative mood, at most 72 characters, with no trailing period. The `commit-msg` hook runs [commitlint](https://commitlint.js.org/) with [`.commitlintrc.yaml`](../.commitlintrc.yaml) on each commit message, and the `PR title` workflow runs the same hook on the title. If you cloned before the hook existed, run `uv run pre-commit install` again.

Pull requests are squash-merged, so the title becomes the commit on `main` and decides the release (below). Write it for the changelog: say what changes for someone using rulepack.

## Releasing

The pull request title decides the version bump: `feat` is a minor bump, `fix` and `perf` a patch, and `!` a major bump once past `1.0` (during `0.x` it bumps the minor version). Other types release nothing.

After the merge, the `versioning` job in `ci.yml` runs semantic-release on `main`: it commits the bump, `CHANGELOG.md`, `uv.lock` and the tags in the documentation, tags that commit, creates the GitHub release and moves the `v<major>` tag. Pull requests carry no release commit, so open pull requests never compete for the same version. The `Release-owned files` job in `ci.yml` fails a pull request that edits `CHANGELOG.md` or the project version in `pyproject.toml`.

The job runs the `python-semantic-release` version pinned in the `release` dependency group of `pyproject.toml` and locked in `uv.lock`. To change it, edit that pin and run `uv lock`; Dependabot opens these bumps as pull requests.

The repository settings these workflows rely on are in [docs/maintaining.md](../docs/maintaining.md).
