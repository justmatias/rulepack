# Rulepack architecture

## Where does a change belong?

| If you want to change… | Start here |
| --- | --- |
| A command, flag or how results print | [cli](rulepack/cli/) |
| Project discovery, TOML settings or path resolution | [config](rulepack/config/) |
| Which packs a project selects and which commits supply them | [packs](rulepack/packs/) |
| Which checks ast-grep sees after combining sources | [rules](rulepack/rules/) |
| Which files to scan and whether findings fail lint | [lint](rulepack/lint/) |
| How to run ast-grep or decode its output | [engine](rulepack/engine/) |
| How to test the checks themselves | [verify](rulepack/verify/) |
| Project setup or agent feedback | [init](rulepack/init/) or [hook](rulepack/hook/) |

For a new command, register its module in [COMMANDS](rulepack/cli/dispatcher.py).
The console entry point calls `rulepack.cli:main`. The dispatcher parses the
first argument, imports the selected module and passes the remaining arguments
to its `main`. Keep argument parsing and presentation there. Put reusable
behavior in the feature package so callers can use it without importing the CLI.

Import another package through its `__init__.py` exports. Dependencies run
from CLI to features. For example, verification reuses lint's step runner,
lint asks rules for a configuration, and the rules package loads packs. Each dependency
points one way. Config stays independent of features and the engine. The
engine can depend only on [utils](rulepack/utils/) within Rulepack.
See the [import-linter contracts](pyproject.toml#L43) for the exact boundaries.

## Follow one lint run

From this checkout, after [setup](.github/CONTRIBUTING.md#set-up), run

```bash
uv run rulepack lint --json --files rulepack/cli/dispatcher.py
```

1. [The lint command](rulepack/cli/lint.py) calls [resolve_config](rulepack/config/resolve.py),
   filters the requested path through the project's file selection rules and
   builds a `LintRun`. An empty selection skips the scan. Omitting file
   selection entirely requests a full scan.
2. [run_lint_scan](rulepack/lint/steps.py) opens the [ast-grep configuration](rulepack/rules/merged_sgconfig.py).
   The rules package loads the selected packs and combines their checks with local checks.
   It can reuse a standalone project configuration or keep a generated one
   alive in a temporary directory for the duration of the scan.
3. `run_scan_step` asks the engine to run ast-grep with streaming JSON.
   The [parser](rulepack/engine/findings.py) returns findings or an engine
   error. [judge_scan](rulepack/lint/verdict.py) returns a failed
   step if there is an error or even one finding, regardless of severity.
4. [report_results](rulepack/cli/report.py) writes the step under `scan` on
   stdout. A clean scan has `ok: true`, `skipped: null` and `findings: []`.
   The command returns 0 for success, 1 for a failed step and 2 for errors
   such as invalid configuration.

[Verification](rulepack/verify/steps.py) instead runs the selected rule tests,
fixture checks and source pack validation. Its [StepRun](rulepack/lint/models.py)
holds the project configuration, output format and optional ast-grep config path.
Keep file selection, staged blobs and SARIF output on the lint-only subclass
`LintRun`. Rule tests and fixtures share the
configuration builder. A packs-only run checks the source project directly.

## How packs reach the scan

[load_packs](rulepack/packs/sources.py) groups selections by source. Local
sources use their directories directly. For Git sources, the
[lock](rulepack/packs/lock.py) records the pinned commit for a configured
source. [Fetch](rulepack/packs/fetch.py) supplies that commit from the cache
or fetches it on a miss. A cold cache never means choosing a newer revision.
Use the [upgrade workflow](rulepack/packs/upgrade.py) to change pins.

Once a source is available, the packs package reads its catalog and builds the selected
packs. Keep validation in `build_packs` so selection and
[source checks](rulepack/verify/source_packs.py) enforce the same rules.

## Tests and compatibility

Mirror the owning package under [tests](tests/). Test a verdict in
[tests/lint](tests/lint/), argument handling in [tests/cli](tests/cli/) and
installed behavior in [tests/wheel](tests/wheel/). Check the package fixtures
and [shared fixtures](tests/conftest.py) before adding setup.

Consumers depend on command names, flags, exit codes, output formats and
the files they commit, including project TOML, pack manifests and locks.
For example, the [hook runner](rulepack/hook/runner.py) reads lint JSON back
into step results. When changing serialization, test what that reader receives.
Update the [user guides](website/src/content/docs/) alongside command, flag
or configuration changes.
