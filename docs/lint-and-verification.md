# What lint and verification share

Keep the current types in `rulepack.lint`. After [#379](https://github.com/justmatias/rulepack/issues/379),
the CLI reports results. Verification still uses the lint package's public
exports, and lint never imports verification. A packs-only run constructs a
`LintRun`, but it never opens the merged lint config or prepares a scan.

## Inputs by step

| Step | Data read from the run | How the step uses it |
| --- | --- | --- |
| Rules | Project root, checks directory, `sgconfig`, `output` | Run rule tests, explain missing checks and capture tool output for JSON. |
| Fixtures | Project root, invalid fixture paths, checks directory, `sgconfig` | Always scan in JSON stream mode and require a match under each declared path. |
| Packs | Project root, `source_lint.require_examples` | Look for `packs.toml` and validate source packs if present. |
| Lint scan | Project root, checks directory, scan exclusions, invalid fixture paths, Git root, `sgconfig`, `output`, `files`, `staged_blobs`, `sarif_path` | Exclude fixtures on full scans, target selected files, reconstruct staged content or write SARIF. |

[Verification](../rulepack/verify/steps.py) opens one config when rules or
fixtures are selected and includes tests only for rules. The last three
[run fields](../rulepack/lint/models.py) in the scan row belong solely to lint.

## Shared behavior

- `StepResult` keeps one wire format for the CLI and hook. Diagnostics precede
  structured matches in JSON `findings`. Verification consumes fixture matches
  internally and returns diagnostics on failure.
- [`run_step`](../rulepack/lint/steps.py) logs each action and turns
  `LintError`, `ConfigError` and `ToolNotFoundError` raised inside it into a
  failed result. Verification can continue to the next step. A failed step
  yields exit 1. Configuration errors during setup reach the CLI and yield 2.
- `OutputFormat` belongs on the execution side too. It controls rule-test
  capture and scan mode. The CLI selects flags and [renders results](../rulepack/cli/report.py),
  including the distinction between plain and detailed JSON for lint.
- `list_relative_fixtures` computes project-relative paths once per call.
  Lint escapes and anchors them as exclusion globs. Verification passes them
  as literal targets. Both reuse `describe_missing_local_checks`. Missing
  checks can skip rules or a scan, but declared, existing invalid fixtures
  with no effective checks must fail.

## Alternatives considered

Narrowing verification to config, sgconfig and output would prevent access
to scan options. It would also require adapting the typed step runner and
missing-check helper, or replacing the uniform step registry with separate
calls. Verification would still depend on lint for results and errors.

A shared execution module could remove that dependency if it also owned the
error type and both helpers. Moving only the models leaves imports behind.
Moving everything means migrating callers or maintaining lint re-exports,
and extending import checks to keep the module independent of both commands
and the CLI. Neither option simplifies both callers today. Revisit extraction
if verification needs to load independently of lint.
