# Contributing to rulepack

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

- **Bugs and ideas.** Open an [issue](https://github.com/justmatias/rulepack/issues/new/choose). For a larger change, open one before you write the code, so we can agree on the shape first.
- **Security problems.** Don't open a public issue. Follow [SECURITY.md](SECURITY.md).
- **Conduct.** Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

You need Git and [mise](https://mise.jdx.dev/getting-started.html). `mise.toml`
pins the Python, `uv` and Node.js versions that CI uses, and defines the tasks
below.

```bash
git clone https://github.com/justmatias/rulepack
cd rulepack
mise trust                  # lets mise read the repository's mise.toml
mise install                # Python, uv and Node.js
mise exec -- uv sync        # creates .venv with the dev dependencies
mise exec -- uv run pre-commit install   # installs the pre-commit and commit-msg hooks
```

[Activate mise in your shell](https://mise.jdx.dev/getting-started.html#activate-mise)
to put these tools and `.venv` on your `PATH` whenever you enter the repository.
Then you can drop the `mise exec --` prefix. `mise tasks` lists the tasks.

## Make a change

See [the architecture guide](../ARCHITECTURE.md) for where to put a command, feature or test.
Coding agents should also read [AGENTS.md](../AGENTS.md) for the rules a check cannot enforce.

1. Branch from `main` as `type/short-description`, for example `fix/changed-scan-base-ref`. The hooks refuse commits to `main`.
2. Keep each pull request to one logical change, with tests for the behavior it adds or fixes.
3. Before you push, run both and fix everything they report:

   ```bash
   mise run lint   # every pre-commit hook on every file, then the duplication check
   mise run test   # pytest with coverage (100% minimum)
   ```

4. Open the pull request and fill in the template.

The test suite is organized in three tiers: domain tests against `rulepack/core/`
(using fake adapters where ports replace tools) in `tests/core/`, adapter tests
in `tests/adapters/` (with co-located Hypothesis property tests marked
`@pytest.mark.property`), and end-to-end CLI tests in `tests/e2e/` (including
installed-wheel smoke tests in `tests/e2e/wheel/`).
`mise run test` runs the checkout tests with coverage; `mise run test:fast`
runs them in parallel (up to 8 workers) without coverage while iterating locally. Run
`uv run pytest -m property` to run only the property-based tests, and
`uv run pytest -m slow` to run `tests/e2e/wheel/`, which builds the wheel and tests
the installed CLI in a clean consumer project. CI runs this check on Ubuntu with
Python 3.12 and on Windows, on pull requests and pushes to `main`. The
`versioning` job waits for it before creating a release tag.

For multi-line human-facing CLI output where the full rendering is the contract
(such as dry-run diffs or aligned tables), `tests/e2e/` provides a `cli_snapshot`
fixture powered by [syrupy](https://github.com/syrupy-project/syrupy) that scrubs
`tmp_path` prefixes to `<TMP>` and normalizes path separators across platforms.
`tests/core/hook/` provides `report_snapshot` for `hook doctor` reports, which
scrubs the fake project and home paths the same way.
Keep behavioral, JSON, error-path, and short unit assertions inline. When an
intentional output change updates snapshots, run `uv run pytest --snapshot-update`
and review every `.ambr` diff carefully.

## Static analysis in CI

The required **Lint (Python 3.12)** check fails when more than 3% of the Python
lines scanned in `rulepack/` are duplicated. `mise run lint` runs this check;
to run it alone, run `mise run duplication`.
Ruff checks cyclomatic complexity (maximum 10) and suggests simplifications
with its Refurb rules. Pylint also checks complexity, and `import-linter`
enforces the hexagonal layer, adapter, injection and package-privacy contracts
in `pyproject.toml`. When Python files,
`pyproject.toml` or `uv.lock` change, pre-commit runs deptry across the project
to check imports against declared dependencies. When tests or dependencies
change, it also fails on pytest fixtures that nothing uses, and the `test-names`
hook rejects `tests/.*_test.py` files outside `tests/fixtures/`.

## Documentation

Edit the Starlight guides in `website/src/content/docs/`. Run `mise run docs`
to build the site and check its links. See the
[website setup](../website/README.md) for local previews.

## Commits and pull request titles

Commit subjects and pull request titles follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope)!: summary`, in the imperative mood, at most 72 characters, with no trailing period. The `commit-msg` hook runs [commitlint](https://commitlint.js.org/) with [`.commitlintrc.yaml`](../.commitlintrc.yaml) on each commit message, and the `PR title` workflow runs the same hook on the title. If you cloned before the hook existed, run `uv run pre-commit install` again.

Pull requests are squash-merged, so the title becomes the commit on `main` and decides the release (below). Write it for the changelog: say what changes for someone using rulepack.

## Releasing

The pull request title decides the version bump: `feat` is a minor bump, `fix` and `perf` a patch, and `!` a major bump once past `1.0` (during `0.x` it bumps the minor version). Other types release nothing.

After the merge, the `versioning` job in `ci.yml` runs semantic-release on `main`: it commits the bump, `CHANGELOG.md`, `uv.lock` and the tags in the documentation, tags that commit, creates the GitHub release and moves the `v<major>` and `v<major>.<minor>` tags. Pull requests carry no release commit, so open pull requests never compete for the same version. The `Release-owned files` job in `ci.yml` fails a pull request that edits `CHANGELOG.md` or the project version in `pyproject.toml`.

The job runs the `python-semantic-release` version pinned in the `release` dependency group of `pyproject.toml` and locked in `uv.lock`. To change it, edit that pin and run `uv lock`; Dependabot opens these bumps as pull requests.

The repository settings these workflows rely on are in [docs/maintaining.md](../docs/maintaining.md).
