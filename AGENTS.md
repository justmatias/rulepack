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

## Review rules

A reviewer checks these in every pull request. The 10 local rules in `lint/rules/` (`no-deep-package-import`, `no-direct-build-pack`, `no-direct-environ-access`, `no-dynamic-internal-imports`, `no-loose-function-beside-adapter`, `no-path-io-in-core`, `require-abstract-port-method`, `require-strict-model`, `require-subprocess-timeout` and `use-ast-grep-yaml-loader`) enforce the package-import, pack-builder, environment-access, static-import, adapter-function, pure-core, port-method, model-base, subprocess-timeout and ast-grep YAML rules, and the `import-linter` contracts in `pyproject.toml` enforce the `pydantic-settings` ban, core and adapter layer hierarchies, injection/harness/fake-adapter boundaries and package privacy; no linter enforces the rest yet.

- **Reuse test setup.** Before writing setup in a test, look for a fixture in `tests/conftest.py` or the `conftest.py` of the test's package, and use it. Why: a copied setup drifts from the original, and a reviewer found one copy in #252.
- **Assert the state before and after a change.** A test that changes state asserts the state before the action and the state after it. Why: checking only the exit code passes even when nothing changed.
- **Pick the model base for the input.** Use `StrictModel` for models rulepack builds itself and `BoundaryModel` for models that parse outside input (agent payloads, hook files, ast-grep output, YAML, environment, saved state), both from `rulepack.core.shared`. Why: the check `require-strict-model` rejects a direct `BaseModel` subclass, and the base name shows which input the model trusts.
- **Add environment settings in `settings.py`.** `rulepack/adapters/runtime/settings.py` reads the environment into a `BoundaryModel`; add new settings there.
- **Don't disable a lint check project-wide to silence findings.** Fix the cause, or suppress the one line and say why. Why: a project-wide disable also hides every later real finding.
- **Register adapters in one place.** Register a new adapter in a builder function in `rulepack/injections/`, and import it inside that function. Nothing else constructs adapters; tests may. Add a new driven adapter package to `Only injections import driven adapters`, `Adapter layers flow strictly downward`, and `Non-CLI adapters, runtime, and injections cannot import CLI or core feature slices`, give it a `<pkg>.**` privacy contract in `pyproject.toml`, and add its `fake.py` (if any) to `Production code cannot import fake adapters`. Why: a command then loads only what it uses, and features stay on the ports.
- **Keep fake adapters co-located.** Test `rulepack/core/` against the co-located fakes (`rulepack/adapters/engine/fake.py`, `rulepack/adapters/harnesses/fake.py`, `rulepack/adapters/sessions/fake.py`, `rulepack/adapters/storage/fake.py`, `rulepack/adapters/vcs/fake.py`), and list any new `fake.py` under `Production code cannot import fake adapters` in `pyproject.toml`. Why: co-located fakes stay in sync with their adapters and ports.
- **Keep unit tests off the network.** Use a fake or a local fixture instead. Why: network tests flake and slow the suite.
- **Delete a test that cannot fail.** A test that only asserts a mock it configured proves nothing. Why: it gives false confidence in the code.
