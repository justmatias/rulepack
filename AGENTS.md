# Agent guide for rulepack

rulepack runs prose rules as automated checks. The contributor rules live in [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md); this file adds what an agent needs before it edits code.

## Setup and checks

```bash
uv sync                      # dev dependencies
uv run pre-commit install    # the hooks refuse commits to main
uv run poe lint              # every pre-commit hook on every file
uv run poe test              # pytest with coverage, 100% minimum
uv run pytest -m slow        # builds the wheel and tests the installed CLI
uv run poe docs              # strict docs build
```

Run `lint` and `test` before you push, and fix everything they report.

## Layout

- `rulepack/`: the package. `cli.py` is the entry point; `packs/` loads and selects rule packs from sources; `lint/` and `sgconfig.py` build the ast-grep config; `config/` parses `.rulepack.toml`.
- `tests/`: pytest suites that mirror the package layout. Shared fixtures live in `conftest.py`.
- `docs/`: user documentation, built with MkDocs in strict mode.
- `docs/specs/`: planned work. Each spec lists its dependencies and acceptance criteria. When a spec ships, delete it in the same PR and remove its row from `docs/specs/README.md`.

## Branches, commits and pull requests

- Branch from `main` as `type/short-description`, for example `fix/changed-scan-base-ref`.
- Commit subjects and PR titles use Conventional Commits: `type(scope)!: summary`, imperative, at most 72 characters, no trailing period. The `PR title` workflow checks titles.
- Pull requests are squash-merged, so the title becomes the commit on `main` and decides the release. Write it for someone who uses rulepack.
- Keep one logical change per pull request, with tests for the behavior it adds or fixes.
- Fill in `.github/pull_request_template.md`.

## Rules to know before you edit

- Do not hand-edit `rulepack.lock`; `rulepack packs upgrade` writes it.
- Do not change a release version or `CHANGELOG.md` by hand; semantic-release does this after merge.
- A change to commands, flags or configuration must update `docs/` in the same pull request.
