# Complexity baseline

Measured on `main` at `6d178d1` (rulepack 0.48.1). It answers [#390](https://github.com/justmatias/rulepack/issues/390), a follow-up to #375.

**Verdict: the existing checks suffice. Add no new guard.** Ruff and Pylint already fail a function whose McCabe complexity is above 10, and Pylint already caps branches, arguments and locals. The most complex function in `rulepack/` is at that limit and every other function is well below it.

## What the checks enforce today

| Check | Metric | Limit | Where it runs |
|---|---|---:|---|
| Ruff `C901` (`lint.extend-select` in `pyproject.toml`) | McCabe complexity | 10 (Ruff default) | `rulepack/`, `tests/`, `scripts/` |
| Pylint `pylint.extensions.mccabe` (`load-plugins`) | McCabe complexity (`R1260`) | 10 (Pylint default) | same |
| Pylint core | branches (`R0912`) | 12 | same |
| Pylint core | arguments (`R0913`) | 5 | same |
| Pylint core | local variables (`R0914`) | 15 | same |

Both tools run in pre-commit, and the required **Lint (Python 3.12)** check runs pre-commit. The only suppression of these limits is `rulepack/cli/commands/lint.py:84 scan` (`too-many-arguments`, one Typer parameter per flag).

## Reproduce the baseline

The commands print every function above a floor of 1 for each metric, so they list all values. The pinned versions are the ones in `.pre-commit-config.yaml`.

```console
uvx ruff@0.17.8 check --no-fix --isolated --preview \
  --select C901,PLR0912,PLR0913,PLR0914 \
  --config lint.mccabe.max-complexity=1 --config lint.pylint.max-branches=1 \
  --config lint.pylint.max-args=1 --config lint.pylint.max-locals=1 \
  --output-format concise --extend-exclude tests/fixtures rulepack
```

Run it with `tests` instead of `rulepack` for test setup. Each line ends in `(value > 1)`. A metric a function does not print is 1 or lower, and the tables show it as 0. Ruff counts locals without the arguments, and Pylint counts them with the arguments. Ruff leaves `self` out of the parameter count and Pylint counts it, so a method such as `reconcile` (`self` plus 4) sits at Pylint's limit of 5.

## Production: `rulepack/` (243 functions)

Top functions by McCabe complexity. Only one function is above 7.

| CC | branches | params | locals | function |
|---:|---:|---:|---:|---|
| 10 | 5 | 3 | 9 | `rulepack/hook/format.py:316 _format_within_budget` |
| 7 | 6 | 4 | 4 | `rulepack/hook/state.py:62 reconcile` |
| 7 | 6 | 3 | 4 | `rulepack/lint/scan/sarif.py:45 validate_sarif_destination` |
| 7 | 6 | 0 | 5 | `rulepack/hook/harnesses/payload.py:11 parse_patch_paths` |
| 6 | 6 | 0 | 5 | `rulepack/rules/description.py:21 describe_rules` |
| 6 | 5 | 6 | 4 | `rulepack/cli/commands/lint.py:84 scan` |
| 6 | 5 | 3 | 10 | `rulepack/packs/upgrade.py:56 plan_upgrade` |

Maxima: CC 10, branches 6, parameters 6 (`scan`, suppressed) then 5, locals 10. Functions at or above CC 5: 27. At or above CC 7: 4.

## Test setup: `tests/` (771 functions)

| CC | branches | params | locals | function |
|---:|---:|---:|---:|---|
| 8 | 7 | 0 | 8 | `tests/hook/helpers.py:64 generate_patches` |
| 6 | 3 | 2 | 6 | `tests/packs/test_fetch.py:176 test_run_git_timeout_interrupts_stub_when_child_holds_output_handles` |
| 4 | 4 | 4 | 4 | `tests/cli/helpers.py:5 write_user_rule` |

Maxima: CC 8, branches 7, parameters 5, locals 9. Test bodies are long and linear (statements up to 27), so only the helper `generate_patches` has real control flow.

## Where simpler control flow would help

- `hook/format.py:316 _format_within_budget` is the only function at the limit. It carries three `while` loops and two closures: `append` changes `remaining` through `nonlocal` and `lines` in place, and `footer` closes over `error_lines`, `groups` and `note_lines`. Moving the budget state into a small object would remove the `nonlocal` and the closures. It is also the longest function at 25 statements.
- `hook/state.py:62 reconcile` groups the findings, carries over unscanned files and collects the new findings in one body. Each of the three phases could be its own function.
- `lint/scan/sarif.py:45 validate_sarif_destination` and `hook/harnesses/payload.py:11 parse_patch_paths` have 6 branches in 37 and 23 lines. The branches are sequential, not nested. Splitting `validate_sarif_destination` into input-file, rule-folder and existing-report checks would help. `parse_patch_paths` is already flat and needs nothing.

None of these is a defect, and none blocks the recommendation.

## Do we need a regression guard?

No. A new function above 10 already fails both tools. The check below uses a function with ten `if` statements:

```console
$ uvx ruff@0.17.8 check --no-fix --config pyproject.toml --select C901 regress.py
regress.py:1:5: complex-structure: `regress` is too complex (11 > 10)
$ uvx --from pylint==4.2.1 pylint --load-plugins=pylint.extensions.mccabe \
    --disable=all --enable=too-complex regress.py
regress.py:1:0: R1260: 'regress' is too complex. The McCabe rating is 11 (too-complex)
```

The remaining gap is headroom: the second most complex function is 7, so a regression from 7 to 10 passes. A tighter limit would fail on existing code:

| `max-complexity` | Existing functions that fail |
|---:|---|
| 10 (today) | none |
| 9 | 1: `_format_within_budget` (10) |
| 7 | 4 in `rulepack/` and 1 in `tests/` |

Lowering to 9 means simplifying one function first, and the gain is one decision point of headroom. It is not worth a separate change. If `_format_within_budget` is simplified for another reason, add `[tool.ruff.lint.mccabe] max-complexity = 9` and the matching Pylint `max-complexity` in that change, so the two tools agree. Do not add a file-length limit.

A hand-rolled AST count that adds boolean operators and comprehensions rates `reconcile` at 19, and neither tool counts them that way. It would wrongly suggest that the limit of 10 is already exceeded. Use the tool values above, because they are what CI enforces.
