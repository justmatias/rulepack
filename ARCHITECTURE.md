# Rulepack architecture

## Where does a change belong?

| If you want to change… | Start here |
| --- | --- |
| A command, flag or how results print | [cli](rulepack/cli/) |
| Project discovery, TOML settings or path resolution | [config](rulepack/config/) |
| Which packs a project selects and which commits supply them | [packs](rulepack/packs/) |
| Which checks ast-grep sees after combining sources | [rules](rulepack/rules/) |
| How ast-grep YAML and rule documents are read, and how `sgconfig.yml` is read and opened for ast-grep | [sgconfig](rulepack/sgconfig.py) |
| Which files to scan and whether findings fail lint | [lint](rulepack/lint/) |
| How to run ast-grep or decode its output | [engine](rulepack/engine/) |
| How to validate a pack source | [verify](rulepack/verify/) |
| Project setup or agent feedback | [init](rulepack/init.py) or [hook](rulepack/hook/) |
| Low-level Git, path, text and file helpers shared across packages | [utils](rulepack/utils/) |

For a new command, add a module to [cli/commands](rulepack/cli/commands/) and
register its typed handler or subapp in the [root app](rulepack/cli/application.py).
Typer owns command registration, input parsing, help and usage errors.
Flags and output shared by several commands live in [cli](rulepack/cli/).
The console entry point calls `rulepack.cli:main`.

`lint` and `hook post-edit`/`stop` run often enough that importing Typer matters,
so [dispatch](rulepack/cli/dispatch.py) first offers the arguments to a
[stdlib parser](rulepack/cli/fast_path.py). It accepts only invocations Typer
reads the same way. Help, `--version`, unknown flags, invalid combinations and
every other command go to the [root app](rulepack/cli/application.py). Both
routes call the same Typer-free handler, in [cli/lint.py](rulepack/cli/lint.py)
or [cli/hook.py](rulepack/cli/hook.py). A new or changed flag on these commands
needs both parsers, and a parity case in
[the fast path tests](tests/cli/test_fast_path.py).

The CLI is a boundary, not a feature. CLI handlers translate typed arguments
into domain values — reusing the feature packages' Pydantic validation, such
as `PackReference.parse` and `SourceArgument.parse` — and render results.
Typer contexts, Typer exit exceptions, Rich renderables and console writes
belong to the CLI layer. Feature APIs accept ordinary Python or Pydantic
values and return domain results or raise domain errors. The
[import-linter contracts](pyproject.toml#L57) keep it that way: features and
the shared modules (`rulepack.errors`, `rulepack.sgconfig`) cannot import
`rulepack.cli`, `typer` or `rich`, directly or indirectly.

Import another package through its `__init__.py` exports. Dependencies run
from CLI to features. For example, lint asks rules for a configuration, and the rules package loads packs. Each dependency
points one way. Config stays independent of features and the engine. The
engine can depend only on [utils](rulepack/utils/) within Rulepack.
[sgconfig](rulepack/sgconfig.py) is a single module at the package root because
packs, rules and verify all read ast-grep files through it. It can depend only
on config and utils, so any feature package can import it without a cycle.
See the [import-linter contracts](pyproject.toml#L55) for the exact boundaries.

## Name a function

A module-level function that starts with one of these verbs keeps its meaning:

| Verb | Meaning |
| --- | --- |
| `find_` | May find nothing: returns `None` or an empty result |
| `locate_` | Always returns a location |
| `read_` | Reads one file or one command's output |
| `load_` | Combines several files or steps |

## Follow one lint run

From this checkout, after [setup](.github/CONTRIBUTING.md#set-up), run

```bash
uv run rulepack lint --json rulepack/cli/application.py
```

1. [The fast path](rulepack/cli/fast_path.py) parses the flags, or
   [the lint command](rulepack/cli/commands/lint.py) does when it declines.
   [run_lint](rulepack/cli/lint.py) calls
   [resolve_config](rulepack/config/resolve.py) and builds a `LintRun` with
   [select_scan](rulepack/lint/selection/files.py), which keeps requested paths
   that exist and are not excluded. An empty selection skips the scan. Omitting
   file selection entirely requests a full scan.
2. [run_lint_scan](rulepack/lint/scan/run.py) opens the [ast-grep configuration](rulepack/rules/merged_sgconfig.py).
   The rules package loads the selected packs and reads the local and personal checks.
   [RuleSelection.select](rulepack/rules/selection.py) decides which of them run: a project
   check that ast-grep loads replaces a pack check with its ID, and a personal rule
   runs only when no running check has its ID. The rule files are rendered
   from that one selection. The configuration can reuse a standalone project
   configuration or keep a generated one alive in a temporary directory for the
   duration of the scan.
3. `run_scan_step` takes that configuration's path and asks the engine to run
   ast-grep once. A targeted scan adds
   `--inspect entity` to that run, is skipped when no rule applies to any of its
   files, and returns the files a rule did apply to. Without `--json`, the step
   fails if ast-grep printed findings or exited nonzero, and the CLI writes
   ast-grep's own report. With `--json`, ast-grep streams JSON.
   The [parser](rulepack/engine/findings.py) returns findings or an engine
   error. [judge_scan](rulepack/lint/scan/verdict.py) returns a failed
   step if there is an error or even one finding, regardless of severity.
4. [report_results](rulepack/cli/report.py) logs the step's status and, with
   `--json`, writes the step under `scan` on stdout. A clean scan has `ok: true`,
   `skipped: null` and `findings: []`.
   The command returns 0 for success, 1 for a failed step and 2 for errors
   such as invalid configuration.

Lint's [selection](rulepack/lint/selection/) subpackage owns Git and the
files a scan reads. Its [scan](rulepack/lint/scan/) subpackage runs ast-grep
on that selection, and an import contract keeps the dependency one-way.
[Lint's models](rulepack/lint/models.py) hold the lint error and step result
that the CLI and hooks read.

[Pack validation](rulepack/verify/source_packs.py) reads the local manifest directly,
checks that exported checks have examples in the rule test documents that
[`SourceCatalog`](rulepack/packs/catalog/building.py) reads from inside the source,
and runs the source's configured rule tests.

## How packs reach the scan

[load_pack_checks](rulepack/packs/loading.py) groups selections by source. Local
sources use their directories directly. For Git sources, the
[lock](rulepack/packs/sources/lock.py) records the pinned commit for a configured
source. [Fetch](rulepack/packs/sources/fetch.py) supplies that commit from the cache
or fetches it on a miss. A cold cache never means choosing a newer revision.
Lock and [upgrade](rulepack/packs/upgrade.py) both resolve and validate pins
through [resolve_lock](rulepack/packs/planning.py) before writing. Upgrades
pick newer version tags first, then update `.rulepack.toml` and `rulepack.lock`
once validation passes.

Once a source is available, the packs package reads its catalog and builds the selected
packs. Keep validation in [`SourceCatalog.build_packs`](rulepack/packs/catalog/building.py) so normal loading, proposed-lock
validation, previous-pin diffs and
[source checks](rulepack/verify/source_packs.py) enforce the same rules.

## Follow an init run

1. [The init command](rulepack/cli/commands/init.py) picks the Git root, or the
   current directory outside Git, and calls
   [init_project](rulepack/init.py).
2. When a `.rulepack.toml` already applies there, `init_project` writes
   nothing. Otherwise it writes the config and, with `--local-checks`, a
   placeholder in `lint/rules/`, skipping files that exist.
3. The command logs each file it created, or that the config already exists.
   Selecting packs, locking them with `rulepack packs lock` and linting are
   separate steps.

## Follow an agent hook

1. The [fast path](rulepack/cli/fast_path.py), or the
   [hook command](rulepack/cli/commands/hook.py), parses arguments.
   [deliver_hook_event](rulepack/cli/hook.py) sets the log level,
   starts the clock, reads stdin and calls
   [run_hook_event](rulepack/hook/runner.py), which passes the payload to
   [select_harness](rulepack/hook/harnesses/). The adapter normalizes
   the working directory, edited paths, session identity and continuation flag
   into a `HookInput`. [setup.py](rulepack/hook/harnesses/setup.py) declares each
   agent's hook files, events, edit tools and matcher. An agent with the standard
   payload and response needs only that setup, and `Harness` handles it, as it
   does for Claude Code and Codex, whose stop payloads can be indistinguishable.
   An agent with its own format also gets a
   [provider](rulepack/hook/harnesses/providers/) and a place in `select_harness`.
   Cursor reports through `additional_context` after a tool and
   `followup_message` on stop, and uses `conversation_id` when `session_id`
   is absent. It skips the scan on `afterFileEdit`, whose response the agent
   never reads, and leaves the findings to stop.
2. [HookRunner.scan](rulepack/hook/runner.py) yields one scan per edited project
   or scans changed files on a fresh stop. Each timeout counts from the same
   start. `run_hook_event` keeps completed scans if a later one fails.
3. `HookRunner.report` chooses the budget and recovery command.
   [FindingsReporter.report](rulepack/hook/report.py) takes one lock across the
   scans that carry a `SessionScope`, within the hook's deadline. It reduces each
   of those to new occurrences using [history matching](rulepack/hook/state.py),
   and filters the rest with the [severity policy](rulepack/hook/policy.py).
   The lock and histories live in the user's cache folder, never in the shared
   temp directory, where one account's lock would block another's.
4. [FindingsFormatter.format](rulepack/hook/format.py) fits one line per error
   and finding into the report. The reporter uses
   the omitted occurrences to exclude unseen findings before saving history
   atomically under the lock. The adapter's `write` turns the lines into a
   `HookResult`, which holds the warnings, output and exit code the CLI prints.

The [setup](rulepack/hook/setup/) subpackage holds what only `install`,
`uninstall` and `doctor` need, so a hook run never imports it.
`rulepack hook install` plans its change in [install.py](rulepack/hook/setup/install.py)
from the same setups, and `rulepack hook uninstall` plans its removals in
[uninstall.py](rulepack/hook/setup/uninstall.py).
[settings_file.py](rulepack/hook/setup/settings_file.py) reads each scope's files, then
renders and writes them without dropping what they hold.

`rulepack hook doctor` runs no hook. [Discovery](rulepack/hook/setup/discovery.py)
reads each harness's project and user hook files into registrations, and
[diagnose_hooks](rulepack/hook/setup/doctor.py) checks them statically.

### Verification boundary

[Sanitized CLI cases](tests/cli/hook/test_harnesses.py) replay representative
payloads and check process output, history and continuation suppression.
They are synthetic examples. Cursor cases use the post-tool and stop fields
Cursor 3.34.23 reads.

## Tests and compatibility

Every `tests/<path>/test_<name>.py` file mirrors `rulepack/<path>/<name>.py`,
and the `test-layout` hook ([`lint/check_test_layout.py`](lint/check_test_layout.py))
fails when a test file has no matching module. Modules without a dedicated test
file are allowed. Two folders are exempt: [tests/cli](tests/cli/), which is
organized by command and behavior, and [tests/wheel](tests/wheel/), which tests
the installed package. Put each rule's edge cases in its owning package (for
example, verdicts in [tests/lint](tests/lint/) and pack catalog or lock checks
in [tests/packs](tests/packs/)). Keep CLI tests in [tests/cli](tests/cli/) for
command arguments, output, exit codes and a few end-to-end flows, and put
installed behavior in [tests/wheel](tests/wheel/). `run_rulepack` and `scan`
live in [tests/cli/conftest.py](tests/cli/conftest.py), so those CLI helpers
are only available to tests under `tests/cli/`. Check the package fixtures and
[shared fixtures](tests/conftest.py) before adding setup.

Consumers depend on command names, flags, exit codes, output formats and
the files they commit, including project TOML, pack manifests and locks.
For example, CI and agents parse `rulepack lint --json`. When changing
serialization, test what such a reader receives.
Update the [user guides](website/src/content/docs/) alongside command, flag
or configuration changes.
