# Evaluating PyCracks for Rulepack backward compatibility checks

Investigation for [#399](https://github.com/justmatias/rulepack/issues/399), evaluated against `main` (post-`v0.32.0` baseline) using `pycracks==0.21.0`.

## Recommendation

**No integration.** Do not add `ELC/PyCracks` to Rulepack's CI or release workflow.

Instead, keep compatibility checks in a small, dedicated black-box `pytest` suite (extending `tests/wheel/` or adding `tests/compat/`) backed by committed, frozen fixtures for supported consumer artifacts and CLI contracts.

## Supported contracts and release tags

### Consumer contracts

Rulepack's supported consumer surface spans:

- **Configuration and lockfile artifacts**: `.rulepack.toml` (settings, pack selection, overrides), `rulepack.lock` (locked pack source pins), and `packs.toml` (remote pack source manifests).
- **CLI behavior**: `rulepack init`, `lint`, `test`, `packs`, `hook`, `config`, and `version` exit codes.
- **Machine-readable outputs**: `rulepack lint --json` (`StepResult` JSON map), `rulepack lint --sarif` (SARIF 2.1.0), and `rulepack hook` stdin/stdout payloads.
- **Installed distribution**: the built wheel's `rulepack` and bundled `ast-grep` console scripts (`tests/wheel/test_installed_wheel.py`).

### Representative release tags

Recent tags on `main` include `v0.32.0` (current baseline), `v0.31.20`, `v0.31.0`, `v0.30.0`, and `v0.29.3`, alongside the floating major tag `v0` updated by the `versioning` job in `.github/workflows/ci.yml`.

## How PyCracks 0.21.0 works with Rulepack

Inspecting `pycracks==0.21.0` (`pycracks/pycracks.py`) shows five concrete friction points with Rulepack's setup:

1. **Single-tag selection only**: `get_latest_version()` runs `git describe --abbrev=0 --tags`. It cannot target multiple prior releases or a pinned compatibility baseline.
2. **0.x SemVer mismatch**: `is_breaking_change_expected()` checks `target_version.major > latest_version.major`. During `0.x`, `python-semantic-release` bumps the minor version on breaking changes (`0.32.0 -> 0.33.0`), so `major_increased` is always `False` and PyCracks rejects intentional `0.x` breaking releases (`feat!:`).
3. **Python Semantic Release on non-releasing PRs**: `semantic-release version --print` emits nothing for `docs:`, `refactor:`, `test:`, or `chore:` PRs, which causes `pycracks -t ""` to fail version parsing or comparison.
4. **CI checkout and remote tag fetches**: `fetch_tags()` fetches `refs/tags/*:refs/tags/*` from every remote before running. PR jobs use shallow `actions/checkout@v7` (`fetch-depth: 1`), and Rulepack force-moves the `v0` tag on release.
5. **Working-tree mutation and stale files**: `chekcout_paths_from_reference()` runs `git checkout <tag> -- <path>` directly in the working tree without deleting newer files added since `<tag>`. Its cleanup (`git reset HEAD && git checkout .`) leaves behind untracked files that existed at `<tag>` but were removed or moved in `HEAD` (11 untracked files remained after Trial 1).
6. **Execution target with `uv`**: `uvx pycracks==0.21.0 -c "uv run --no-sync pytest ..."` runs against the editable working tree rather than a built wheel unless the test itself builds and installs a wheel (as `tests/wheel/` does).

## Disposable checkout trials

All trials ran in a disposable clone against `v0.32.0` with `uvx pycracks==0.21.0`.

| Scenario | Command | Exit | Runtime | Result |
| --- | --- | --- | --- | --- |
| Internal refactor (`HEAD` vs `v0.32.0`), full suite | `uvx pycracks==0.21.0 -p tests -t 0.32.1 -c "uv run --no-sync pytest -q --maxfail=3 tests"` | `1` | `12.47s` | **False positive.** Old unit tests imported refactored internal modules (`rulepack.cli`, `rulepack.verify`, `rulepack.rules`) and left 11 untracked files in `tests/`. |
| Internal refactor (`HEAD` vs `v0.32.0`), wheel test | `uvx pycracks==0.21.0 -p tests/wheel -t 0.32.1 -c "uv run --no-sync pytest -q tests/wheel"` | `0` | `19.59s` | Passed. `tests/wheel` builds the wheel and invokes `rulepack` black-box. |
| Compatible change on `v0.32.0`, wheel test | `uvx pycracks==0.21.0 -p tests/wheel -t 0.32.1 -c "uv run --no-sync pytest -q tests/wheel"` | `0` | `18.64s` | Passed. |
| Deliberate contract break on `v0.32.0` (renamed `"scan"` key in `--json`) | `uvx pycracks==0.21.0 -p tests/wheel -t 0.32.1 -c "uv run --no-sync pytest -q tests/wheel"` | `1` | `16.78s` | Caught the break (`Breaking Changes detected and major not updated`). |
| Deliberate breaking change with `0.x` minor bump | `uvx pycracks==0.21.0 -p tests/wheel -t 0.33.0 -c "uv run --no-sync pytest -q tests/wheel"` | `1` | `22.34s` | **False failure for `0.x`.** Rejected despite minor bump. |
| Direct pytest baseline (no PyCracks) | `uv run --no-sync pytest -q tests/wheel` | `0` | `21.34s` | Passed with no git mutation or network fetch. |

## Artifact and payload coverage gaps

`tests/wheel/test_installed_wheel.py` currently verifies `rulepack init` and `rulepack lint --json` on a newly initialized project. Whether or not PyCracks is used, the following contracts still need dedicated, committed compatibility fixtures:

- Frozen `.rulepack.toml`, `rulepack.lock`, and `packs.toml` snapshots from supported prior releases.
- CLI exit-code contracts (clean run, findings, configuration/usage errors).
- `--sarif` (SARIF 2.1.0) and `rulepack hook` stdin/stdout payload schemas.

## Comparison: PyCracks vs. direct pytest compatibility suite

| Dimension | PyCracks (`0.21.0`) | Direct `pytest` compatibility suite |
| --- | --- | --- |
| Runtime (`tests/wheel`) | `16.8s–22.3s` | `21.3s` |
| False positives | High on unit tests (breaks on internal refactors); rejects intentional `0.x` breaking bumps | Low (tests only public CLI and artifact contracts) |
| Missed breaks | Misses regressions against releases older than the single latest tag; misses any contract not already in `tests/wheel` | Covers every committed release fixture explicitly |
| Maintenance cost | Requires `fetch-depth: 0`, remote tag fetch handling, `0.x` workarounds, and git-cleanliness guards | Standard `pytest` fixtures in-repo; no extra tool or release-gate plumbing |

Required CI and release gates were left unchanged during this investigation.
