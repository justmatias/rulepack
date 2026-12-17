# Rulepack architecture

## Where does a change belong?

| If you want to change… | Start here |
| --- | --- |
| A command, flag or how results print | [cli](rulepack/cli/) |
| Project discovery, TOML settings or path resolution | [config](rulepack/config/) |
| Which packs a project selects and which commits supply them | [packs](rulepack/packs/) |
| Which checks ast-grep sees after combining sources | [rules](rulepack/rules/) |
| How ast-grep YAML, rule documents and `sgconfig.yml` are read | [sgconfig](rulepack/sgconfig.py) |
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
[sgconfig](rulepack/sgconfig.py) is a single module at the package root because
packs, rules and verify all read ast-grep files through it. It can depend only
on config and utils, so any feature package can import it without a cycle.
See the [import-linter contracts](pyproject.toml#L49) for the exact boundaries.

## Follow one lint run

From this checkout, after [setup](.github/CONTRIBUTING.md#set-up), run

```bash
uv run rulepack lint --json --files rulepack/cli/dispatcher.py
```

1. [The lint command](rulepack/cli/lint.py) parses the flags, calls
   [resolve_config](rulepack/config/resolve.py) and builds a `LintRun` with
   [select_scan](rulepack/lint/selection.py), which filters the requested path
   through the project's file selection rules. An empty selection skips the
   scan. Omitting file selection entirely requests a full scan.
2. [run_lint_scan](rulepack/lint/scan.py) opens the [ast-grep configuration](rulepack/rules/merged_sgconfig.py).
   The rules package loads the selected packs and reads the local and personal checks.
   [RuleSelection.select](rulepack/rules/selection.py) decides which of them run: a project
   check that ast-grep loads replaces a pack check with its ID, and a personal rule
   runs only when no running check has its ID. The rule and test files are rendered
   from that one selection. The configuration can reuse a standalone project
   configuration or keep a generated one alive in a temporary directory for the
   duration of the scan.
   With a [SARIF destination](rulepack/lint/sarif.py), it first refuses one that would replace or add
   to a lint input and removes the previous report, so a failed or
   interrupted scan leaves none to upload.
3. `run_scan_step` asks the engine to run ast-grep with streaming JSON.
   The [parser](rulepack/engine/findings.py) returns findings or an engine
   error. [judge_scan](rulepack/lint/verdict.py) returns a failed
   step if there is an error or even one finding, regardless of severity.
4. [report_results](rulepack/cli/report.py) writes the step under `scan` on
   stdout. A clean scan has `ok: true`, `skipped: null` and `findings: []`.
   The command returns 0 for success, 1 for a failed step and 2 for errors
   such as invalid configuration.

[Verification](rulepack/verify/steps.py) uses the [shared step runner](rulepack/lint/steps.py)
to run the selected rule tests,
fixture checks and source pack validation. Its [StepRun](rulepack/lint/models.py)
holds the project configuration, output format and optional ast-grep config path.
Keep file selection, staged blobs and SARIF output on the lint-only subclass
`LintRun`. Keep flag grammar and conflicts in the CLI, and decide which files
each scan mode reads in `select_scan`. Rule tests and fixtures share the
configuration builder. A packs-only run checks the source project directly.
Verification and rule generation share [pack test discovery](rulepack/rules/pack_cases.py)
so overlapping directories contribute each file once.

## How packs reach the scan

[load_packs](rulepack/packs/sources.py) groups selections by source. Local
sources use their directories directly. For Git sources, the
[lock](rulepack/packs/lock.py) records the pinned commit for a configured
source. [Fetch](rulepack/packs/fetch.py) supplies that commit from the cache
or fetches it on a miss. A cold cache never means choosing a newer revision.
Lock, update, preview, pack addition and [upgrade](rulepack/packs/upgrade.py)
all resolve and validate proposed locks through
[plan_source_lock](rulepack/packs/planning.py) before writing. Update previews compare all refreshed
sources and report removals. Upgrades compare only the plan's changed pins.

Once a source is available, the packs package reads its catalog and builds the selected
packs. Keep validation in `build_packs` so normal loading, proposed-lock
validation, previous-pin diffs and
[source checks](rulepack/verify/source_packs.py) enforce the same rules.

## Follow an init run

1. [The init command](rulepack/cli/init.py) parses the options and passes them
   to [build_plan](rulepack/init/plan.py), with a callback that asks for the
   checks folder only when a person is at a terminal.
2. `build_plan` rejects conflicting sources before anything is written and
   returns an `InitPlan`: each file with its action (`create`, `append` or
   `skip`), plus the packs to select and the sources to lock. The plan decides
   whether there is anything to do. The [pre-commit](rulepack/init/pre_commit.py)
   and [Poe](rulepack/init/poe.py) planners preserve existing YAML and TOML.
   Both use [planned files and templates](rulepack/init/files.py).
3. The CLI prints the plan, then stops for a dry run, a no-op plan or a
   declined prompt. Otherwise it calls `InitPlan.apply`, which writes the
   files and then selects packs and locks sources from the same plan, and
   runs lint on the result.

## Follow an agent hook

1. The [CLI](rulepack/cli/hook.py) starts the clock, parses arguments and passes
   stdin to [select_harness](rulepack/hook/harnesses/). The adapter normalizes
   the working directory, edited paths, session identity and continuation flag
   into a `HookInput`. Each [provider](rulepack/hook/harnesses/providers/) has its own
   module. Claude Code and Codex inherit the same
   response from `Harness` because their stop payloads can be indistinguishable.
   Cursor reports through `additional_context` after a tool and
   `followup_message` on stop, and uses `conversation_id` when `session_id`
   is absent. It skips the scan on `afterFileEdit`, whose response the agent
   never reads, and leaves the findings to stop.
2. [HookRunner.scan](rulepack/hook/runner.py) yields one scan per edited project
   or scans changed files on a fresh stop. Each timeout counts from the same
   start. The CLI keeps completed scans if a later one fails.
3. `HookRunner.report` chooses the budget and recovery command.
   [HookSession.report](rulepack/hook/session.py) takes one lock across tracked
   projects using the earliest deadline. Each session prepares new occurrences
   using [history matching](rulepack/hook/state.py) and [severity policy](rulepack/hook/policy.py).
4. [FindingsFormatter.format](rulepack/hook/format.py) fits errors, grouped
   locations and optional notes into one report. Each prepared delivery uses
   the omitted occurrences to exclude unseen findings before saving history
   atomically under the lock. The CLI hands the lines to the adapter's `write`.

### Verification boundary

[Sanitized CLI cases](tests/cli/hook/test_harnesses.py) replay representative
payloads and check process output, history and continuation suppression.
They are synthetic examples. Cursor cases use the post-tool and stop fields
Cursor 3.34.23 reads.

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
