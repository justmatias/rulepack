# Contributing to rulepack

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

- **Bugs and ideas.** Open an [issue](https://github.com/justmatias/rulepack/issues/new/choose). For a larger change, open one before you write the code, so we can agree on the shape first.
- **Security problems.** Don't open a public issue. Follow [SECURITY.md](SECURITY.md).
- **Conduct.** Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

You need Git and [mise](https://mise.jdx.dev/getting-started.html). `mise.toml`
pins the Python, `uv`, Node.js and AEL versions that CI uses, and defines the tasks
below.

```bash
git clone https://github.com/justmatias/rulepack
cd rulepack
mise trust                  # lets mise read the repository's mise.toml
mise install                # Python, uv, Node.js and ael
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
3. Before you push, run all three and fix everything they report:

   ```bash
   mise run lint   # every pre-commit hook on every file
   mise run test   # pytest with coverage (100% minimum)
   mise exec -- ael check --strict   # see Architecture spec below
   ```

4. Open the pull request and fill in the template.

Run `uv run pytest -m slow` to build the wheel and test the installed CLI in a
clean consumer project. CI runs this check on Python 3.12 on pull requests and
pushes to `main`. The `versioning` job waits for it before creating a release tag.

## Architecture spec

[`.ael/`](../.ael) describes the components, their boundaries, the decisions
behind them and the tests that guard them, for [AEL](https://github.com/0xff-ai/ael).

```bash
ael contract rulepack/lint/scan/run.py   # what applies to one file
ael check --strict                       # compare the code with the spec
mise run ael-ui                          # browse the spec; open the printed address
```

The check fails when a test bound in the spec, or a pinned signature, changes.
If the change is intended, run `ael pin`, commit `.ael/ael.pins` and say in the
pull request why it is safe. While a change under `.ael/` is uncommitted, add
`--allow-spec-edit` to the check.

## Static analysis in CI

The required **Lint (Python 3.12)** check fails when more than 3% of the Python
lines scanned in `rulepack/` are duplicated. To run it locally, run
`mise run duplication`.
Ruff checks cyclomatic complexity (maximum 10) and suggests simplifications
with its Refurb rules. Pylint also checks complexity. When Python files,
`pyproject.toml` or `uv.lock` change, pre-commit runs deptry across the project
to check imports against declared dependencies. When tests or dependencies
change, it also fails on pytest fixtures that nothing uses. It also checks
that test files outside `tests/cli/` and `tests/wheel/` mirror a module in
`rulepack/`.

## Documentation

Edit the Starlight guides in `website/src/content/docs/`. Run `mise run docs`
to build the site and check its links. See the
[website setup](../website/README.md) for local previews.

## Commits and pull request titles

Commit subjects and pull request titles follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope)!: summary`, in the imperative mood, at most 72 characters, with no trailing period. The `commit-msg` hook runs [commitlint](https://commitlint.js.org/) with [`.commitlintrc.yaml`](../.commitlintrc.yaml) on each commit message, and the `PR title` workflow runs the same hook on the title. If you cloned before the hook existed, run `uv run pre-commit install` again.

Pull requests are squash-merged, so the title becomes the commit on `main` and decides the release (below). Write it for the changelog: say what changes for someone using rulepack.

## Releasing

The pull request title decides the version bump: `feat` is a minor bump, `fix` and `perf` a patch, and `!` a major bump once past `1.0` (during `0.x` it bumps the minor version). Other types release nothing.

After the merge, the `versioning` job in `ci.yml` runs semantic-release on `main`: it commits the bump, `CHANGELOG.md`, `uv.lock` and the tags in the documentation, tags that commit, creates the GitHub release and moves the `v<major>` tag. Pull requests carry no release commit, so open pull requests never compete for the same version. The `Release-owned files` job in `ci.yml` fails a pull request that edits `CHANGELOG.md` or the project version in `pyproject.toml`.

The job runs the `python-semantic-release` version pinned in the `release` dependency group of `pyproject.toml` and locked in `uv.lock`. To change it, edit that pin and run `uv lock`; Dependabot opens these bumps as pull requests. The security and publish jobs run the `pip-audit` and `twine` versions pinned the same way in the `audit` and `publish` groups.

The repository settings these workflows rely on are in [docs/maintaining.md](../docs/maintaining.md).
