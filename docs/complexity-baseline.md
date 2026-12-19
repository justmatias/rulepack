# Complexity baseline

Measured 2026-12-18 on `main`. Follow-up to #375, tracked by #390.

## Reproduce it

```console
python scripts/complexity_baseline.py rulepack tests
```

Run it with the project's Python (3.12+). The script reads the standard-library
AST, so no extra tool is needed and the numbers do not depend on a tool version.
Per function it prints cyclomatic complexity (CC), branch count, parameter count
and local variable count, sorted by complexity.

## What the existing checks enforce

`pyproject.toml` loads the pylint McCabe extension with no explicit
`max-complexity`. Running the checker alone on the most complex production file:

```console
pylint --disable=all --enable=too-complex rulepack/hook/state.py
```

rates it `10.00/10`: the most complex function in `rulepack/`
(`hook/state.py:52 reconcile`, CC 19 by the AST count) is **not flagged**. The
current configuration is not a working regression guard.

## Baseline - production (`rulepack/`, 243 functions)

| CC | branches | params | locals | function |
|---:|---:|---:|---:|---|
| 19 | 7 | 6 | 19 | `rulepack/hook/state.py:52 reconcile` |
| 15 | 7 | 4 | 12 | `rulepack/hook/format.py:298 _format_within_budget` |
| 14 | 5 | 3 | 8 | `rulepack/hook/harnesses/providers/antigravity.py:44 parse` |
| 14 | 4 | 4 | 12 | `rulepack/hook/format.py:241 _format_omission_footer` |
| 14 | 3 | 3 | 16 | `rulepack/rules/merged_sgconfig.py:82 plan_sgconfig` |
| 13 | 6 | 3 | 12 | `rulepack/lint/scan/sarif.py:44 validate_sarif_destination` |
| 13 | 5 | 1 | 12 | `rulepack/rules/description.py:21 describe_rules` |
| 12 | 5 | 1 | 12 | `rulepack/cli/commands/config.py:10 main` |
| 10 | 5 | 1 | 11 | `rulepack/lint/scan/run.py:51 run_scan_step` |

9 functions are above CC 10; exactly one is above 15.

## Baseline - tests (`tests/`, 740 functions)

| CC | branches | params | locals | function |
|---:|---:|---:|---:|---|
| 15 | 0 | 4 | 13 | `tests/packs/test_selection.py:14 test_round_trip_preserves_config_when_managing_pack_selection` |
| 14 | 1 | 5 | 18 | `tests/cli/packs/test_update.py:41 test_update_preview_matches_the_written_lock_when_pins_move_or_leave` |
| 14 | 0 | 5 | 14 | `tests/packs/test_upgrade.py:71 test_upgrade_refreshes_once_per_run_when_branch_and_tag_share_a_url` |
| 14 | 0 | 5 | 10 | `tests/cli/hook/test_deduplication.py:12 test_post_edit_and_stop_deduplicate_when_findings_change_across_edits` |
| 14 | 0 | 4 | 15 | `tests/cli/init/test_sources.py:298 test_init_finishes_the_pack_selection_when_rerun_after_a_failed_fetch` |

Test functions have branches 0-1: their complexity comes from parameters and
long linear setup, not control flow. A threshold applied to tests would mostly
measure fixture size, so keep tests out of the guard.

## Hot spots worth refactoring

- `hook/state.py:52 reconcile` - the reconciliation loop where the delivered-count
  bookkeeping lives; it needs focused tests before any split.
- `hook/format.py` (`_format_within_budget`, `_format_omission_footer`) - two
  formatters over 14.
- `hook/harnesses/providers/antigravity.py:44 parse` and
  `rules/merged_sgconfig.py:82 plan_sgconfig` - both at 14.

## Recommendation

The current checks do not gate complexity, so a small ratchet is justified:

```toml
[tool.pylint]
max-complexity = 20
```

- Existing code passes (the maximum is 19), including `reconcile`.
- A new regression - any function with 21+ decision points - fails the existing
  pylint run, with no new tool or CI job.
- After `reconcile` is split (follow-up), lower it to 15, which the remaining
  functions already satisfy.

Do not add a file-length limit: it penalizes long data tables and pressures
splitting files that are fine.
