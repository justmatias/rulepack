# Agent guide for rulepack

rulepack runs prose rules as automated checks. The contributor rules live in [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md); this file adds what an agent needs before it edits code.

## Setup, checks and pull requests

Follow [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) for setup, the checks to run, branch and commit names, commit and pull request titles, and the pull request template.

## Rules to know before you edit

- Keep checks specific to rulepack in `lint/`. Add reusable checks and their tests to the appropriate mstack pack. When moving an existing check, upgrade the pack pin in the same change that removes the local copy so enforcement continues.
- Do not hand-edit `rulepack.lock`; `rulepack packs upgrade` writes it.
- A change to commands, flags or configuration must update `website/src/content/docs/` in the same pull request.
- When setup or contributor workflows change, update the affected instructions in the same pull request.
- Run new or changed examples as written and check that the results match the docs. Update or remove references to renamed or deleted commands, scripts and files.

## Architecture spec (AEL)

`.ael/` records the components, their boundaries, the decisions behind them and
the tests that guard them. `mise install` provides `ael`.

- Before you edit a file, run `ael contract <file>`.
- After you edit, run `ael check --strict` and the tests the contract names.
- Add a decision to `.ael/` in the pull request that implements it.
- Put an entry about one area in `.ael/<area>/<area>.k`, a consumer contract in `.ael/interfaces.k`, and components and anything spanning areas in `.ael/system.k`.

You may do these without asking:

- Add components, decisions and test bindings.
- Re-pin a changed test or signature with `ael pin`, or update a binding for a renamed or moved test. List each one in the pull request description, with why the test is not weaker or the signature change is safe.

Ask first before you remove or loosen a boundary, invariant or decision, or drop
a test binding. If nobody can answer, leave that part out and raise it in the
pull request.

An uncommitted change under `.ael/` makes `ael check` exit 3. For a change you
are allowed to make, run `ael check --allow-spec-edit --strict`. Do not merge
your own pull request.

The `ael-*` skills tell you to stop before any change to a committed spec. The
rules above take precedence. AEL generates those skills, so do not edit them.

## Review rules

A reviewer checks these in every pull request. The local checks `no-direct-build-pack` and `no-direct-environ-access` enforce the pack-builder and environment-access rules; no linter enforces the rest yet.

- **Reuse test setup.** Before writing setup in a test, look for a fixture in `tests/conftest.py` or the `conftest.py` of the test's package, and use it. Why: a copied setup drifts from the original, and a reviewer found one copy in #252.
- **Assert the state before and after a change.** A test that changes state asserts the state before the action and the state after it. Why: checking only the exit code passes even when nothing changed.
- **Build packs in one place.** The local check `no-direct-build-pack` fails a direct call to `build_pack` outside `SourceCatalog.build_packs`, so build packs through `build_packs`, which both pack selection and source lint use. Why: a second loop drifts from the first, which is how `validate_pack_selection` came to skip checks that `lint` enforces (#247).
- **Model data with pydantic.** Use `pydantic.BaseModel` for data models. Why: a model validates its fields and gives them a JSON schema.
- **Keep environment settings off `pydantic-settings`.** `rulepack/utils/settings.py` reads the environment into a `BaseModel`; add new settings there. Why: importing `pydantic-settings` slowed every command and agent hook.
- **Read the environment in one place.** The local check `no-direct-environ-access` fails `os.environ` and `os.getenv` in `rulepack/` outside `rulepack/utils/environment.py`; use its helpers or add one there. Why: scattered reads hide what the environment changes.
- **Keep unit tests off the network.** Use a fake or a local fixture instead. Why: network tests flake and slow the suite.
- **Delete a test that cannot fail.** A test that only asserts a mock it configured proves nothing. Why: it gives false confidence in the code.
