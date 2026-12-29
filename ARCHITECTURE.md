# Rulepack architecture

## Where does a change belong?

| If you want to change… | Start here |
| --- | --- |
| A command, flag or how results print | [adapters/cli](rulepack/adapters/cli/) |
| Project discovery, TOML settings, path resolution, `init` scaffolding, the lock and pack manifest files and the catalog cache | [adapters/storage](rulepack/adapters/storage/) |
| Which packs a project selects and which commits supply them | [core/packs](rulepack/core/packs/) |
| Which checks ast-grep sees after combining sources | [core/rules](rulepack/core/rules/) |
| How ast-grep YAML and rule documents are read, and how `sgconfig.yml` is read and opened for ast-grep | [adapters/engine](rulepack/adapters/engine/) |
| Which files to scan and whether findings fail lint | [core/lint](rulepack/core/lint/) |
| How to run ast-grep or decode its output | [adapters/engine](rulepack/adapters/engine/) |
| How to validate a pack source | [core/verify](rulepack/core/verify.py) |
| Agent feedback | [core/hook](rulepack/core/hook/) |
| Each agent's hook payload, response and settings files | [adapters/harnesses](rulepack/adapters/harnesses/) |
| The history of findings reported in a session, and its lock | [adapters/sessions](rulepack/adapters/sessions/) |
| Shared errors, models, path/text helpers and deadlines | [core](rulepack/core/) |
| Process environment, runtime settings, atomic I/O, argv batching and timing | [adapters/runtime](rulepack/adapters/runtime/) |
| What rulepack asks of version control | [core/ports](rulepack/core/ports/vcs.py) |
| What rulepack asks of the rule engine | [core/ports](rulepack/core/ports/engine.py) |
| What rulepack asks of the file system | [core/ports](rulepack/core/ports/storage.py) |
| What hooks ask of hook files and session histories | [core/ports](rulepack/core/ports/hook.py) |
| How Git is run and its output decoded | [adapters/vcs](rulepack/adapters/vcs/) |
| Which adapter backs a port | [injections](rulepack/injections/) |

For a new command, add a module to [adapters/cli/commands](rulepack/adapters/cli/commands/) and
register its typed handler or subapp in the [root app](rulepack/adapters/cli/application.py).
Typer owns command registration, input parsing, help and usage errors.
Flags and output shared by several commands live in [adapters/cli](rulepack/adapters/cli/).
The console entry point calls `rulepack.adapters.cli:main`.

The CLI is a boundary, not a feature. CLI handlers translate typed arguments
into domain values — reusing the feature packages' Pydantic validation, such
as `PackReference.parse` and `SourceArgument.parse` — and render results.
Typer contexts, Typer exit exceptions, Rich renderables and console writes
belong to the CLI layer. Feature APIs accept ordinary Python or Pydantic
values and return domain results or raise domain errors. The
[import-linter contracts](pyproject.toml#L123) keep it that way: features,
core (`rulepack.core`), the non-CLI adapters (`rulepack.adapters`), and
`rulepack.injections` cannot import `rulepack.adapters.cli`, `typer` or `rich`,
directly or indirectly.

Features reach Git, ast-grep and project files through the [ports](rulepack/core/ports/).
[injections](rulepack/injections/) assembles the program: it registers the
adapters behind the ports in a dishka container, one provider module per kind of
adapter. A CLI command that needs a port builds one container, gets the port from
it and passes it down, so features and core never see the container. Import
contracts let only `injections` import the Git, engine, storage and sessions
adapters, only `adapters/cli` import `injections`, and only `injections` import
dishka. The harness codecs drive the program and have no port, so `adapters/cli`
also imports [adapters/harnesses](rulepack/adapters/harnesses/) directly. Tests
can pass the
[fake Git adapters](rulepack/adapters/vcs/fake.py), the
[fake engine](rulepack/adapters/engine/fake.py) or the
[fake catalog store](rulepack/adapters/storage/fake.py) instead.

Import another package through its `__init__.py` exports. Dependencies run
from CLI to features. For example, lint loads the selected packs and asks
core/rules for a scanner. Each dependency points one way. The
[storage adapter](rulepack/adapters/storage/) reads checks only through the
engine port. The
[engine adapter](rulepack/adapters/engine/) can depend only on
[adapters/runtime](rulepack/adapters/runtime/) and [core](rulepack/core/) within
Rulepack. [core/rules](rulepack/core/rules/) reaches it only through the port and
takes the pack checks already loaded, so it does not depend on packs. Models that
several packages share live in [core/models](rulepack/core/models/), which has no
exports: import its submodules.
See the [import-linter contracts](pyproject.toml#L54) for the exact boundaries.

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
uv run rulepack lint --json rulepack/adapters/cli/application.py
```

1. [The lint command](rulepack/adapters/cli/commands/lint.py) parses the flags, calls
   [resolve_config](rulepack/adapters/storage/project.py) and builds a `LintRun` with
   [select_scan](rulepack/core/lint/selection.py), which keeps requested paths
   that exist and are not excluded. An empty selection skips the scan. Omitting
   file selection entirely requests a full scan.
2. [run_lint_scan](rulepack/core/lint/scan.py) loads the selected packs and opens a
   [scanner](rulepack/core/rules/planning.py), which reads the local and personal
   checks through the [RuleEngine port](rulepack/core/ports/engine.py).
   [RuleSelection.select](rulepack/core/models/rules.py) decides which of them run: a project
   check that ast-grep loads replaces a pack check with its ID, and a personal rule
   runs only when no running check has its ID. The rule files are rendered
   from that one selection. The
   [ast-grep adapter](rulepack/adapters/engine/ast_grep/engine.py) can reuse a
   standalone project configuration or keep a generated one alive in a temporary
   directory for the duration of the scan.
3. `run_scan_step` takes that scanner and asks it to run ast-grep once. A targeted scan adds
   `--inspect entity` to that run, is skipped when no rule applies to any of its
   files, and returns the files a rule did apply to. Without `--json`, the step
   fails if ast-grep printed findings or exited nonzero, and the CLI writes
   ast-grep's own report. With `--json`, ast-grep streams JSON.
   The [parser](rulepack/adapters/engine/ast_grep/findings.py) returns findings or an engine
   error. [run_findings_step](rulepack/core/lint/scan.py) returns a
   failed step if there is an error or even one finding, regardless of severity.
4. [report_results](rulepack/adapters/cli/report.py) logs the step's status and, with
   `--json`, writes the step under `scan` on stdout. A clean scan has `ok: true`,
   `skipped: null` and `findings: []`.
   The command returns 0 for success, 1 for a failed step and 2 for errors
   such as invalid configuration.

Lint's [selection](rulepack/core/lint/selection.py) module owns the files a scan
reads, and asks [WorkspaceVcs](rulepack/core/ports/vcs.py) which files changed.
Its [scan](rulepack/core/lint/scan.py) module runs ast-grep on that selection, and
an import contract keeps the dependency one-way.
[Lint's models](rulepack/core/models/lint.py) hold the step results
that the CLI and hooks read.

[Pack validation](rulepack/core/verify.py) reads the local manifest through the store,
checks that exported checks have examples in the rule test documents that
[read_source_rule_tests](rulepack/adapters/engine/ast_grep/discovery.py) reads from inside the source,
and runs the source's configured rule tests.

## How packs reach the scan

[load_pack_checks](rulepack/core/packs/loading.py) groups selections by source. Local
sources use their directories directly. For Git sources, the
[lock](rulepack/adapters/storage/project.py) records the pinned commit for a configured
source. The [Git source adapter](rulepack/adapters/vcs/git/sources.py) supplies
that commit from the cache or fetches it on a miss. A cold cache never means choosing a newer revision.
The [catalog cache](rulepack/adapters/storage/catalog.py) stores what was read from a
locked commit; bump its `CATALOG_FORMAT` when loading changes. Path sources are
read on every run.
[Lock and upgrade](rulepack/core/packs/locking.py) both fetch and validate proposed
pins before writing. Upgrades pick newer version tags first, then update
`.rulepack.toml` and `rulepack.lock` once validation passes.

Once a source is available, core/packs reads its catalog through the store and builds the selected
packs. Keep validation in [`SourceCatalog.build_packs`](rulepack/core/models/packs.py) so normal loading, proposed-lock
validation, previous-pin diffs and
[source checks](rulepack/core/verify.py) enforce the same rules.

## Follow an init run

1. [The init command](rulepack/adapters/cli/commands/init.py) picks the Git root, or the
   current directory outside Git, and calls
   [init_project](rulepack/adapters/storage/project.py) on the
   [ProjectStore port](rulepack/core/ports/storage.py).
2. When a `.rulepack.toml` already applies there, `init_project` writes
   nothing. Otherwise it writes the config and, with `--local-checks`, a
   placeholder in `lint/rules/`, skipping files that exist.
3. The command logs each file it created, or that the config already exists.
   Selecting packs, locking them with `rulepack packs lock` and linting are
   separate steps.

## Follow an agent hook

1. The [CLI](rulepack/adapters/cli/commands/hook.py) parses arguments, sets the log level,
   starts the clock, reads stdin and passes the payload to
   [select_harness](rulepack/adapters/harnesses/harness.py). The adapter decodes
   the working directory and session identity into a `HookInput`: a
   `PostEditInput` adds the edited paths, a `StopInput` the continuation flag.
   The CLI passes it to [run_hook_event](rulepack/core/hook/runner.py).
   [HARNESS_SETUPS](rulepack/core/models/hook.py) declares each agent's hook
   files, events, edit tools and matcher. An agent with the standard
   payload and response needs only that setup, and `Harness` handles it, as it
   does for Claude Code and Codex, whose stop payloads can be indistinguishable.
   An agent with its own format also gets a `Harness` subclass in
   [harness.py](rulepack/adapters/harnesses/harness.py) and a place in
   `select_harness`.
   Cursor reports through `additional_context` after a tool and
   `followup_message` on stop, and uses `conversation_id` when `session_id`
   is absent. It skips the scan on `afterFileEdit`, whose response the agent
   never reads, and leaves the findings to stop.
2. [HookRunner.scan](rulepack/core/hook/runner.py) yields one scan per edited project
   or scans changed files on a fresh stop. Each timeout counts from the same
   start. `run_hook_event` keeps completed scans if a later one fails.
3. `HookRunner.report` chooses the budget and recovery command.
   [FindingsReporter.report](rulepack/core/hook/history.py) takes one lock across the
   `TrackedScan`s, which carry a `SessionScope`, within the hook's deadline. It
   reduces each of those to new occurrences using history matching in the same module,
   and filters the rest with the [severity policy](rulepack/core/hook/policy.py).
   The [session store](rulepack/adapters/sessions/sqlite.py) keeps the lock and
   histories in the user's cache folder, never in the shared
   temp directory, where one account's lock would block another's.
4. [FindingsFormatter.format](rulepack/core/hook/format.py) fits one line per error
   and finding into the report. The reporter uses
   the omitted occurrences to exclude unseen findings before saving history
   atomically under the lock. `run_hook_event` returns the lines and warnings,
   and the harness's `write` turns the lines into a `HookResult`, which holds the
   output and exit code the CLI prints.

[The hook settings reader](rulepack/adapters/harnesses/files.py) reads each
harness's project and user hook files, and
[hook_files.py](rulepack/core/hook/hook_files.py) parses them into registrations
and collects where each hook event is registered. From those files and the same
setups, [changes.py](rulepack/core/hook/changes.py) plans what
`rulepack hook install` adds and `rulepack hook uninstall` removes, and renders
the result without dropping what the files hold.
[write_settings_file](rulepack/adapters/harnesses/settings_file.py) writes it.

`rulepack hook doctor` runs no hook.
[diagnose_hooks](rulepack/core/hook/doctor.py) checks them statically.

### Verification boundary

[Sanitized CLI cases](tests/cli/hook/test_harnesses.py) replay representative
payloads and check process output, history and continuation suppression.
They are synthetic examples. Cursor cases use the post-tool and stop fields
Cursor 3.34.23 reads.

## Tests and compatibility

Test files under `tests/` use the `test_*.py` naming convention, and the
`test-names` hook in [`.pre-commit-config.yaml`](.pre-commit-config.yaml)
rejects `*_test.py` files outside `tests/fixtures/`. Put each rule's edge
cases in its owning package (for
example, verdicts in [tests/core/lint](tests/core/lint/) and pack catalog or lock checks
in [tests/core/packs](tests/core/packs/)), and file format cases in
[tests/adapters/storage](tests/adapters/storage/). Keep CLI tests in [tests/cli](tests/cli/) for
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
