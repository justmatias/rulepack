---
title: "Reference"
---

Every command, flag and configuration key. To add rulepack to a repo, start with [Getting started](/getting-started/).

## Commands

| Command | What it does |
| --- | --- |
| `rulepack version` | Prints the installed version. Also available as `rulepack --version`. |
| `rulepack init` | Scaffolds the layout (below). |
| `rulepack lint` | Scans the repo with the checks (below). |
| `rulepack test` | Tests the checks: rule tests, invalid fixtures and `packs.toml` (below). |
| `rulepack packs add SOURCE/PACK ... [--source NAME=URL@REF]` | Selects one or more packs, builds them as `lint` does and locks the sources. A missing pack, a missing check or a check listed twice fails before anything is written. With only `--source`, lists the supplied sources without writing config or lock files. |
| `rulepack packs remove SOURCE/PACK ...` | Deselects packs and removes a source and its pin when its last selected pack is removed. |
| `rulepack packs lock` | Pins every git source in `rulepack.lock` and fetches it. Pins whose `git` and `ref` still match the config are kept. |
| `rulepack packs update [--dry-run] [SOURCE ...]` | Re-resolves the refs of the named git sources (default: all) and rewrites their pins. It saves nothing when a new commit can't build a selected pack. With `--dry-run`, shows old and proposed commits and the added, removed or changed selected rules, and, with no source names, the pins it will remove because their sources are no longer Git sources (`NAME: COMMIT -> (removed)`). It fails the same way and leaves the project config and lockfile unchanged. When the old commit can't build a selected pack, it reports the rule diff as unavailable and lists the proposed checks, so a repaired commit can replace a broken pin. |
| `rulepack packs upgrade [--dry-run] [SOURCE ...]` | Moves the named git sources (default: all) to their newest version and prints the rule changes as a Markdown list ([details](#upgrading-sources)). With `--dry-run`, writes nothing. |
| `rulepack packs list [--json]` | Lists every source's packs and checks, with each git source's locked commit. |
| `rulepack config [--checks-dir DIR] [--rules] [--json]` | Prints the resolved config and where each value comes from. If `--rules` cannot launch ast-grep, the command exits with code 2 and writes the error to stderr. Stdout stays empty. |
| `rulepack hook post-edit [--notes] [--min-severity LEVEL]`, `rulepack hook stop [--notes] [--min-severity LEVEL]` | Agent hooks (below). |

Add `--rules` to see the rules resolved for project lint. Each entry shows the
rule ID, its project file or `source/pack` origin, the locked commit for a git
pack, and either its effective severity or the reason it is inactive. A project
rule that replaces a pack rule produces two entries with the same ID. The view
can fetch selected locked sources, just like lint. Personal rules are scoped to
agent hooks.

When several project files declare the same ID and ast-grep loads only one,
the view marks the origin as ambiguous because ast-grep reports the active ID
and severity without its file path.

With `--rules --json`, the top-level `rules` array contains entries with `id`,
`origin`, `commit`, `severity`, and `reason`. Inapplicable fields are `null`.

### `rulepack init`

```text
rulepack init [--checks-dir DIR] [--pre-commit] [--ci github] [--poe]
              [--source NAME=URL@REF ...] [--pack SOURCE/PACK ...] [--dry-run] [--yes]
```

| Flag | Writes |
| --- | --- |
| (always) | `.rulepack.toml` |
| `--checks-dir DIR` | Empty `DIR/rules/` and `DIR/rule-tests/` for the repo's own checks, and `checks_dir = "DIR"` in the config. Without the flag, a person at a terminal is asked whether to keep the repo's own checks in `lint/`; `--yes`, `--dry-run` and a non-terminal stdin skip the question and write no checks folder. |
| `--source NAME=URL@REF` | Declares a git source and pins it in `rulepack.lock`. Repeatable. The final `@` separates the URL and the ref. |
| `--pack SOURCE/PACK` | Selects and locks a pack, including packs from sources supplied with `--source`. Repeatable. |
| `--pre-commit` | The rulepack entry in `.pre-commit-config.yaml`, pinned to the installed version. An existing file gets the entry appended to `repos:`, unless it already names rulepack. |
| `--ci github` | `.github/workflows/rulepack.yml`, which runs `rulepack lint` and `rulepack test`. |
| `--poe` | `lint-rules` and `lint-rules-changed` poe tasks in `pyproject.toml`, or in `poe_tasks.toml` when the repo has no `pyproject.toml`. |

`init` shows the plan and asks first: `--yes` skips the question and `--dry-run` writes nothing. Use `--pack` to update the pack selection in an existing config. Repeating the same command preserves the existing selection and pins. After writing, it runs `rulepack lint` on the new layout.

### `rulepack lint`

```text
rulepack lint [--changed [--base-ref REF | --staged] | --files FILE ...]
              [--personal-rules] [--json | --json-details] [--sarif FILE]
```

Lint runs one step, `scan`: `ast-grep scan` with the repo's checks and the selected packs', skipping the `[scan].exclude` globs and the `[fixtures].invalid` paths. It is skipped when there are no local checks and no selected packs, or when `--changed` or `--files` selected no file. To test the checks themselves, run [`rulepack test`](#rulepack-test).

- **Modes.** The scan fails on findings at every enabled severity. By default it scans the project directory, including hidden directories, subject to ast-grep's ignore files and Rulepack's exclusions. `--changed` scans only the files changed against `[changed].base_ref` (`--base-ref` overrides it, `--staged` uses the staged files; the two can't be combined). When `.rulepack.toml` is in a subdirectory of a Git repository, both changed modes and the stop hook only scan files under that directory. `--files` can explicitly select files outside it. Both targeted modes keep existing files that match no `[scan].exclude` glob or `[fixtures].invalid` path. By default ast-grep determines which languages to scan. Set `[scan].extensions` to limit the file extensions in targeted scans.
- **Exclusions.** All scan modes and edit hooks match `[scan].exclude` against case-sensitive paths relative to the configuration root. Use `/` as the separator. A bare name like `vendor` matches files or directories at any depth. A leading or interior slash anchors the pattern to the root. A trailing slash limits matches to directories, so `cache/` skips directories named `cache` at any depth. Matching directories exclude their contents. In `src/*.py`, `*` stays within one path component, so `src/sub/bad.py` is still scanned. In `**/generated.py`, `**/` matches zero or more directories, so both `generated.py` and `src/generated.py` are skipped.
- **Packs.** The selected packs' checks run next to the repo's own. A local check replaces a pack check with the same ID unless ast-grep skips its file through an ignore file, and two selected packs that define the same ID are an error. A locked commit that is not cached yet is fetched first.
- **Exit codes.** 1 when the scan fails, 2 for a usage, config, lock, git, filesystem or process-launch error (reported to stderr without a Python traceback and without writing to stdout). `--json` prints `{"scan": {ok, skipped, findings}}`.
- **ast-grep scan exits.** JSON-stream and SARIF scans accept valid output from ast-grep exit 0, or exit 1 with findings. Any other exit or malformed output fails the scan as an engine error. Findings emitted before an engine failure are discarded.
- `--personal-rules` also loads personal ast-grep rules from `~/.config/rulepack/lint/rules/`, matching what agent hooks scan. Project rules with the same ID take precedence. Default `rulepack lint`, pre-commit and CI do not load personal rules.
- `--json-details` adds [match ranges and bounded notes](/lint/) to scan findings.
- **SARIF.** `--sarif FILE` writes ast-grep's native SARIF 2.1.0 report of the scan to `FILE`, from the same single scan. Any result still fails the scan, at every enabled severity (`hint` and `info` appear as `note`). A skipped scan writes a valid report with no results. Once the configuration resolves and the files are selected, lint removes an old report, and an ast-grep error or invalid output writes none. Lint exits 2 and leaves `FILE` untouched when it is the project's `.rulepack.toml`, its `rulepack.lock`, a file selected by `--files` or `--changed`, a path inside the checks folder or a local pack source, or an existing file that is not a SARIF report. Different spellings of the same path count as the same path. `--sarif` can't be combined with `--json` or `--json-details`. URIs are relative to the folder lint runs in. The report contains source snippets of each finding, so treat it like the code.
- **Tools.** ast-grep comes from the environment rulepack runs in.

### `rulepack test`

```text
rulepack test [--only STEP ...] [--skip STEP ...] [--json]
```

Test checks the checks, not the repo's code, so it takes no file selection.

| Step | Runs | Skipped when |
| --- | --- | --- |
| `rules` | `ast-grep test --skip-snapshot-tests` on the repo's rule tests and the selected packs', including tests in subfolders of each test folder | there are no local checks and no selected packs, or no rule test files |
| `fixtures` | `ast-grep scan` of the `[fixtures].invalid` paths with the checks `rulepack lint` uses. Each declared file must produce a finding, and each declared directory must contain a file that produces a finding. The step reports all entries without findings and also fails on missing paths or when no checks are available | `[fixtures].invalid` is empty |
| `packs` | loads the repo's own `packs.toml` the way a consumer does. Fails when a listed check ID is missing or a check is absent from all packs and `private`. With `[source_lint].require_examples`, also fails for each check a pack lists that has no `valid` or no `invalid` example in the rule tests. | the repo root has no `packs.toml` |

- **All steps run**, even after a failure. The exit code is 1 if any failed, 2 for a usage, config, lock or git error. `--json` prints `{step: {ok, skipped, findings}}`.
- `--only` and `--skip` choose the steps and must leave at least one. When they leave none, the command exits 2, writes the diagnostic to stderr, and writes nothing to stdout, in text and JSON modes. A selected step with nothing to run, such as `fixtures` when `[fixtures].invalid` is empty, is skipped and still counts as selected.

For the rule test format and where to save tests, see [Write checks for your repo](/own-checks/#test-it).

## Configuration

Every command reads an optional `.rulepack.toml`, found by walking up from the current directory to the git root. A flag wins over the file, and the file over the defaults. Paths are relative to the file. Unknown keys are an error.

```toml
packs = []                       # "<source>/<pack>" names from [sources]; "<source>/*" for all
checks_dir = "lint"              # the repo's own checks in rules/, their tests in rule-tests/

[sources.team]                   # a git source: a tag, branch or commit
git = "https://github.com/your-org/rules"
ref = "v1.0.0"

[sources.local]                  # a path source, never locked
path = "../team-rules"

[pack_overrides]
disable = []                     # pack check IDs to skip
severity = {}                    # check ID = "error" | "warning" | "info" | "hint"

[scan]
exclude = []                     # globs every scan skips
extensions = [".py"]             # optional filter for --changed, --files and hooks

[fixtures]
invalid = []                     # folders or files of code that must break the checks

[source_lint]
require_examples = false         # with a packs.toml: every check a pack lists needs a valid and an invalid example

[hooks]
enabled = true
timeout = 10.0                   # seconds per agent hook run
post_edit_severity = "error"     # minimum severity for post-edit: "error" | "warning" | "info" | "hint"
stop_severity = "warning"        # minimum severity for stop: "error" | "warning" | "info" | "hint"

[changed]
base_ref = "origin/main"
```

`[pack_overrides]` naming a check no selected pack defines is an error.

The repo's own checks come from the first of these that applies:

1. `<checks_dir>/sgconfig.yml`, when it exists: add one only for `utilDirs`, `customLanguages` or extra rule folders.
2. The conventional layout: checks in `<checks_dir>/rules/`, rule tests in `<checks_dir>/rule-tests/`. With the default `checks_dir`, a missing `rules/` means the repo has no checks of its own; a `checks_dir` the file sets must have one.

## Pack sources

A source is a git repo or a folder with a `packs.toml` at its root:

```toml
private = []                     # check IDs that no pack ships on purpose

[packs.python-core]
checks = ["no-bare-except", "no-swallowed-exception"]
```

Rulepack finds the source's ast-grep config the same way, from the source root's `.rulepack.toml` (`checks_dir`, default `lint`). It finds checks by their YAML `id` across `ruleDirs` and matches rule tests by `id` across the directories in `testConfigs`. Directory paths are relative to the sgconfig file (or `checks_dir` for the conventional layout) and must resolve inside the source.

**The lock.** `rulepack.lock`, next to `.rulepack.toml`, records each git source's `git`, `ref` and the `commit` it resolved to. Commit it. `rulepack lint` never writes it, and fails with a message to run `rulepack packs lock` when a selected git source is missing from it or its `git` or `ref` differs from the config. It uses `\n` line endings, so it has the same bytes on every OS.

**The cache.** Locked commits are extracted to `$XDG_CACHE_HOME/rulepack/sources/` (default `~/.cache/rulepack/sources/`), one folder per source URL and commit. A fetch writes to a temporary folder and renames it into place, so an interrupted or parallel fetch, such as from pre-commit hooks running at once, leaves nothing partial. `rulepack lint` needs no network once the locked commit is cached. Network git calls time out after 60 seconds by default; set `RULEPACK_GIT_TIMEOUT` to override the limit in seconds. git's own credentials cover private sources.

### Upgrading sources

What `rulepack packs upgrade` does depends on the source's `ref`:

| `ref` | Result |
| --- | --- |
| A version, `[v]MAJOR.MINOR.PATCH` | Moves to the newest stable version tag, including major ones. It skips prereleases and never moves to an older version. |
| A branch | Pins the branch's newest commit. |
| A commit or any other tag | Stays as it is. |

A version tag is three numbers with an optional lowercase `v`, such as `v7.4.0`, and a `-` suffix makes it a prerelease, such as `v8.0.0-rc.1`. Tags with build metadata (`v7.4.0+build.5`) or fewer numbers (`v7`) count as other tags. A branch named like a version counts as a branch unless a tag has the same name. When two tags name the same version, the one that sorts first as text wins: between `v8.0.0` and `8.0.0`, the ref becomes `8.0.0`.

It updates `.rulepack.toml`, keeping its comments, and `rulepack.lock`. If any new version can't build a selected pack, it saves nothing. `--dry-run` fails the same way. An old pin that can't build a selected pack doesn't block the upgrade: the output reports its rule diff as unavailable and lists the new checks.

The exit code is 0 on success, whether or not anything changed, and 2 for a usage, config, lock or git error. To detect changes in a script, check `git diff` on the two files.

## pre-commit hooks

| Hook | Runs | When |
| --- | --- | --- |
| `rulepack-lint` | `rulepack lint --files` on the staged files | every commit |
| `rulepack-rules` | `rulepack test` | a staged YAML or TOML file, or `rulepack.lock` |

Neither declares a stage, so both run at every stage the repo installs. Set `default_stages: [pre-commit]` in `.pre-commit-config.yaml` to keep them out of the commit-msg stage.

## Upgrade action

`justmatias/rulepack/.github/actions/upgrade` upgrades the sources on a pull request's branch ([workflow](/github-action/#automate-upgrades)). Every release moves the `v<major>` tag.

| Input | Default |
| --- | --- |
| `sources` | Every git source. Names separated by spaces upgrade only those. |

It commits and pushes with the checkout's branch and token. It pushes nothing when nothing changed, and fails if someone pushed during the run or if it runs outside a pull request.

## Agent hooks

`rulepack hook post-edit` and `rulepack hook stop` read a Claude Code, Codex, Cursor or Antigravity hook payload on stdin. Post-edit scans the edited files. Stop scans changed files in Git.

For [Antigravity](/agent-hooks/#antigravity), configure `.agents/hooks.json` with a grouped `PostToolUse` matcher for `write_file` and `edit_file` and a flat `Stop` handler. Both exit 0. Post-edit returns the original `result` plus findings in `overwriteResult` on stdout, skipping failed edits and payloads without a result. Stop returns `decision` set to `continue` and a bounded `reason` only for new findings outside a continuation. Scan failures never request a retry.

For Claude Code and Codex, when a completed scan returns findings meeting the event's severity policy (`[hooks].post_edit_severity`, default `"error"`, for `post-edit`; `[hooks].stop_severity`, default `"warning"`, for `stop`), findings with a missing or unrecognized severity, or an engine error such as a broken rule, the hook writes the findings it has not yet reported in this session, or the diagnostics, to stderr and exits 2 so the agent can show them to the model. Filtered-only scans exit 0 silently without interrupting the agent; set `post_edit_severity = "hint"` and `stop_severity = "hint"` in `.rulepack.toml` or pass `--min-severity hint` to retain full feedback. When the payload signals a continuation (`stop_hook_active: true` or `loop_count > 0`), `stop` exits 0 silently without scanning so automatic corrections run at most once per turn. With a session ID, `post-edit` and `stop` report each finding once per session and project. Findings left out of a bounded report stay unreported, so a later report includes them. [Agent hooks](/agent-hooks/#when-hooks-run) explains when a finding is reported again.

For a Cursor payload, `post-edit` exits 0 and returns `additional_context` JSON on stdout. `stop` exits 0 and returns `followup_message` JSON on stdout, which Cursor submits as the next user message. `conversation_id` is the session key when `session_id` is absent. Wire `post-edit` to `postToolUse` with a matcher for file edits. `afterFileEdit` has no response the agent reads, so `post-edit` skips the scan there and `stop` reports the findings.

Findings are [grouped by project, file, rule and message](/agent-hooks/), prioritized by engine errors and severity, and bounded to 600 characters for `post-edit` and 1600 characters for `stop`. When output is omitted or truncated, the report names the `rulepack lint` command (with `--personal-rules` when personal rules exist) to retrieve full details. `--notes` adds one bounded rule author note per rule ID when budget allows.

If either hook times out or cannot run lint (for example, because of an invalid payload or missing pack), it warns on stderr and exits 0 when it has nothing to report. All projects in a `post-edit` run share the same start time. If a later project fails, the hook stops scanning, warns on stderr that the scan is incomplete, and prints any new findings or diagnostics from completed projects. When it prints those results, Claude Code and Codex exit 2. Cursor exits 0 and does not show that stderr warning to the agent. A locked commit missing from the cache is fetched within the `[hooks] timeout` budget.

Hooks run when the project has a `.rulepack.toml` or the user has a `~/.config/rulepack/lint/rules/` directory. Place personal ast-grep rule YAML files in that directory. Hooks scan with those rules alongside repo rules and selected packs. An active project rule with the same ID takes precedence. Set `[hooks] enabled = false` to turn off hooks for a repo. Personal rules are excluded from `rulepack lint` by default; pass `rulepack lint --personal-rules` to include them on demand.
