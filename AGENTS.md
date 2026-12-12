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

## Review rules

A reviewer checks these in every pull request. No linter enforces them yet.

- **Reuse test setup.** Before writing setup in a test, look for a fixture in `tests/conftest.py` or the `conftest.py` of the test's package, and use it. Why: a copied setup drifts from the original, and a reviewer found one copy in #252.
- **Assert the state before and after a change.** A test that changes state asserts the state before the action and the state after it. Why: checking only the exit code passes even when nothing changed.
- **Build packs in one place.** Build selected packs through `load_packs` or the helper it uses, and do not add a new loop that calls `build_pack`. Why: a second loop drifts from the first, which is how `validate_pack_selection` came to skip checks that `lint` enforces (#247).
- **Model data with pydantic.** Use `pydantic.BaseModel` for data models, and describe each field with `Field(description=...)`, not a `#` comment above it. Why: the description appears in the JSON schema and in editor hovers, and a comment does not.
- **Name the exception a test expects.** `pytest.raises` names the specific exception the behavior promises, not `Exception`. Why: a broad match passes for an unrelated failure.
- **Keep unit tests off the network and the real clock.** Inject a fake clock or wait for the condition the test needs. Why: such tests flake and slow the suite.
- **Delete a test that cannot fail.** A test that only asserts a mock it configured proves nothing. Why: it gives false confidence in the code.
