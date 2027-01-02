---
title: "Reference"
---

Every command, flag and configuration key. To add rulepack to a repo, start with the [CLI quick start](/quick-starts/cli/) or [Why rulepack](/learn/why-rulepack/).

## Commands

| Command | What it does |
| --- | --- |
| `rulepack --help` | Lists commands. Run `rulepack hook --help` or `rulepack packs --help` for arguments and options. |
| `rulepack --version` | Prints the installed version and exits. |
| `rulepack init` | Scaffolds the layout (below). |
| `rulepack lint` | Scans the repo with the checks (below). |
| `rulepack test [--json]` | Runs the project's local ast-grep rule tests (below). |
| `rulepack packs validate [--json]` | Checks the local pack manifest, example coverage and rule tests. |
| `rulepack packs lock` | Pins every git source in `rulepack.lock` and fetches it. Pins whose `git` and `ref` still match the config are kept; a changed `ref` is re-resolved. |
| `rulepack packs upgrade [--dry-run] [SOURCE ...]` | Writes the lock `packs lock` would write, with the named git sources (default: all) moved to their newest version or branch commit, and reports changed or removed pins and configured refs ([details](#upgrading-sources)). With `--dry-run`, writes nothing. |
| `rulepack packs list [--json]` | Lists every source's packs and checks, with each git source's locked commit. |
| `rulepack config [--rules] [--json]` | Prints the resolved config. If `--rules` cannot launch ast-grep, the command exits with code 2 and writes the error to stderr. Stdout stays empty. |
| `rulepack hook post-edit [--min-severity LEVEL]`, `rulepack hook stop [--min-severity LEVEL]` | Agent hooks (below). |
| `rulepack hook install --harness NAME [--global] [--dry-run]` | Registers the agent hooks in an agent's settings file ([details](#rulepack-hook-install)). |
| `rulepack hook uninstall --harness NAME [--global] [--dry-run]` | Removes the rulepack hooks from an agent's settings file ([details](#rulepack-hook-uninstall)). |
| `rulepack hook doctor` | Checks the agent hook setup without running any hook. Exits 0 when no check fails, 1 when one does and 2 for a usage error ([troubleshooting](/learn/agent-hooks/#troubleshooting)). |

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
rulepack init [--local-checks]
```

| Flag | Writes |
| --- | --- |
| (always) | `.rulepack.toml` |
| `--local-checks` | On first setup, `lint/rules/.gitkeep`. |

`init` writes missing files directly and skips existing ones. Edit `.rulepack.toml` to select packs and run `rulepack packs lock`. Run `rulepack lint` separately.

### `rulepack lint`

```text
rulepack lint [--changed [--base-ref REF] [--changed-lines] | FILE ...]
              [--personal-rules] [--json]
```

Lint runs one step, `scan`: `ast-grep scan` with the repo's checks and the selected packs', skipping the `[scan].exclude` globs. It is skipped when there are no local checks and no selected packs, or when a targeted scan selects no files.

- **Modes.** The scan fails on findings at every enabled severity. By default it scans the project directory, including hidden directories, subject to ast-grep's ignore files and Rulepack's exclusions. `--changed` scans only the files changed against the default branch: the first of `origin/HEAD`, `origin/main` and `main` that exists (`--base-ref` picks another ref). When `.rulepack.toml` is in a subdirectory of a Git repository, `--changed` and the stop hook only scan files under that directory. Explicit paths can select files outside that directory, including files on another drive on Windows. Use `--` before paths that start with a dash. Explicit paths and `--changed` are mutually exclusive. Both targeted modes keep existing files that match no `[scan].exclude` glob and that at least one loaded rule applies to, as ast-grep decides. A selection too long for a single process launch — Windows stops one past about 32k command-line characters — is scanned in batches: the batches' findings and exit codes are merged into one scan's.
- **Changed lines.** `--changed-lines` scans the same files as `--changed` and reports only the findings on lines that changed since the merge base, including uncommitted and untracked changes ([example](/learn/scanning-and-overrides/#changed-lines)). A finding that spans several lines counts if any of them changed, the lines next to a deletion count as changed, and a renamed file is reported in full. Before the first commit every finding is reported. It needs `--changed`. Without `--json`, it prints one `path:line:column: severity[rule]: message` line per finding, sorted by path, line and column, instead of ast-grep's report. An edit can cause a finding on a line it did not touch, such as an import that is now unused: this flag omits it, while `rulepack lint` without the flag still reports it.
- **Exclusions.** All scan modes and edit hooks match `[scan].exclude` against case-sensitive paths relative to the configuration root. Use `/` as the separator. A bare name like `vendor` matches files or directories at any depth. A leading or interior slash anchors the pattern to the root. A trailing slash limits matches to directories, so `cache/` skips directories named `cache` at any depth. Matching directories exclude their contents. In `src/*.py`, `*` stays within one path component, so `src/sub/bad.py` is still scanned. In `**/generated.py`, `**/` matches zero or more directories, so both `generated.py` and `src/generated.py` are skipped.
- **Packs.** The selected packs' checks run next to the repo's own. A local check replaces a pack check with the same ID unless ast-grep skips its file through an ignore file, and two selected packs that define the same ID are an error. A locked commit that is not cached yet is fetched first.
- **Exit codes.** 1 when the scan fails, 2 for a usage, config, lock, git, filesystem or process-launch error, including a missing ast-grep (reported to stderr without a Python traceback and without writing to stdout). `--json` prints `{"scan": {ok, skipped, findings}}` with match ranges and bounded notes on each finding ([Scanning and overrides](/learn/scanning-and-overrides/#scan)).
- **ast-grep scan exits.** JSON-stream scans accept valid output from ast-grep exit 0, or exit 1 with findings. Any other exit or malformed output fails the scan as an engine error. Findings emitted before an engine failure are discarded.
- `--personal-rules` also loads personal ast-grep rules from `~/.config/rulepack/lint/rules/`, matching what agent hooks scan. Project rules with the same ID take precedence. Default `rulepack lint`, pre-commit and CI do not load personal rules.
- **Tools.** ast-grep comes from the environment rulepack runs in. Every ast-grep command that `lint`, `test`, `packs validate` and `config --rules` run times out after 300 seconds by default; set `RULEPACK_AST_GREP_TIMEOUT` to override the limit in seconds. After a timeout, `packs validate` exits 1 and the other commands exit 2.

### `rulepack test`

```text
rulepack test [--json]
```

Runs `ast-grep test --skip-snapshot-tests` on the project's own local rule tests (`lint/rule-tests/` or `testConfigs` in `lint/sgconfig.yml`), including nested test files. It uses the bundled `ast-grep` executable without requiring `ast-grep` on `PATH`, and never loads or falls back to pack dependencies.

When no local rule tests are found, the command reports that none were found and exits 0. It exits 0 when tests pass, 1 when a test fails (printing native ast-grep diagnostics), and 2 for a config or operational error. `--json` returns a `rule-tests` object with `ok`, `skipped` and `findings`, and the diagnostics go there instead of stderr.

### `rulepack packs validate`

```text
rulepack packs validate [--json]
```

Run this in a pack source. Validation fails if `packs.toml` is missing, a listed check is missing, or a check belongs to neither a pack nor `private`. Each exported check needs both valid and invalid examples (checks listed only in `private` need none). After manifest, coverage and example-presence checks pass, validation runs the source's configured rule tests with `ast-grep test --skip-snapshot-tests` using the bundled `ast-grep` executable, including nested test files.

The command exits 0 on success and 1 on validation failure, which includes an ast-grep that is missing, cannot start or times out. `--json` returns a `packs` object with `ok`, `skipped` and `findings`, and the error messages go there instead of stderr.

For the rule test format and where to save tests, see [Checks and rule tests](/learn/checks-and-tests/#rule-test).

## Configuration

Every command reads an optional `.rulepack.toml`, found by walking up from the current directory to the git root. A flag wins over the file, and the file over the defaults. Paths are relative to the file. Unknown keys are an error.

Rulepack accepts UTF-8 with or without a byte order mark (BOM) in `.rulepack.toml`, `rulepack.lock`, `packs.toml` and hook settings JSON. When updating a source ref or editing hook settings, it preserves an existing BOM.

```toml
packs = []                       # "<source>/<pack>" names from [sources]; "<source>/*" for all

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
```

`[pack_overrides]` naming a check no selected pack defines is an error.

The repo's own checks live in `lint/`, next to `.rulepack.toml`, and come from the first of these that applies:

1. `lint/sgconfig.yml`, when it exists: add one only for `utilDirs`, `customLanguages` or extra rule folders.
2. The conventional layout: checks in `lint/rules/`, rule tests in `lint/rule-tests/`. A missing `lint/rules/` means the repo has no checks of its own.

## Pack sources

A source is a git repo or a folder with a `packs.toml` at its root. No pack in it can be named `*`, which selects every pack of a source:

```toml
private = []                     # check IDs that no pack ships on purpose

[packs.python-core]
checks = ["no-bare-except", "no-swallowed-exception"]
```

Rulepack finds the source's ast-grep config the same way, in the `lint/` folder at the source root. It finds checks by their YAML `id` across `ruleDirs` and matches rule tests by `id` across the directories in `testConfigs`. Directory paths are relative to the sgconfig file (or `lint/` for the conventional layout) and must resolve inside the source.

**The lock.** `rulepack.lock`, next to `.rulepack.toml`, records each git source's `git`, `ref` and the `commit` it resolved to. Commit it. `rulepack lint` never writes it, and fails with a message to run `rulepack packs lock` when a selected git source is missing from it or its `git` or `ref` differs from the config. It uses `\n` line endings, so it has the same bytes on every OS.

**The cache.** Locked commits are extracted to `$XDG_CACHE_HOME/rulepack/sources/` (default `~/.cache/rulepack/sources/`), one folder per source URL and commit. If `XDG_CACHE_HOME` is empty, unset or relative, rulepack uses `~/.cache` for every rulepack cache: sources, catalogs and hook history. A fetch writes to a temporary folder and renames it into place, so an interrupted or parallel fetch, such as from pre-commit hooks running at once, leaves nothing partial. Parallel fetches against the same source take turns behind a lock file, waiting within the timeout, so they do not collide on the cached clone. `rulepack lint` needs no network once the locked commit is cached. Network git calls time out after 60 seconds by default; set `RULEPACK_GIT_TIMEOUT` to override the limit in seconds. An invalid value of a `RULEPACK_*` variable makes a command that reads it exit 2 with a one-line message, and makes the [agent hooks](#agent-hooks) warn and continue. git's own credentials cover private sources.

The checks read from a locked commit are also cached, in `$XDG_CACHE_HOME/rulepack/catalogs/`, one file per source URL, commit and rulepack version, keeping the 32 most recently used. A missing or damaged file is rebuilt, a cache that cannot be written is skipped, and path sources are always read again. You can delete the folder at any time.

### Upgrading sources

`rulepack packs upgrade` moves the named sources, or all of them when none is named. Every other git source is locked as `rulepack packs lock` would lock it: a pin that matches the config is kept, and a missing or outdated one is resolved. Pins of sources that are no longer git sources in the config are removed.

How a source moves depends on its `ref`:

| `ref` | Result |
| --- | --- |
| A version, `[v]MAJOR.MINOR.PATCH` | Moves to the newest stable version tag, including major ones. It skips prereleases and never moves to an older version. |
| A branch | Pins the branch's newest commit. |
| A commit or any other tag | Never moves. It is pinned if its pin is missing or outdated. |

A version tag is three numbers with an optional lowercase `v`, such as `v7.4.0`, and a `-` suffix makes it a prerelease, such as `v8.0.0-rc.1`. Tags with build metadata (`v7.4.0+build.5`) or fewer numbers (`v7`) count as other tags. A branch named like a version counts as a branch unless a tag has the same name. When two tags name the same version, the one that sorts first as text wins: between `v8.0.0` and `8.0.0`, the ref becomes `8.0.0`.

It updates `.rulepack.toml` when a version tag moves and `rulepack.lock` when a pin changes or is removed. It reports these changes, including a moved config ref when the lock is already current. If any new version can't build a selected pack, it saves nothing. `--dry-run` fails the same way.

The exit code is 0 on success, whether or not anything changed, and 2 for a usage, config, lock or git error. To detect changes in a script, check `git diff` on `.rulepack.toml` and `rulepack.lock`.

## pre-commit hooks

| Hook | Runs | When |
| --- | --- | --- |
| `rulepack-lint` | `rulepack lint --` followed by the staged paths | every commit |

It does not declare a stage, so it runs at every stage the repo installs. Set `default_stages: [pre-commit]` in `.pre-commit-config.yaml` to keep it out of the commit-msg stage.

## Upgrade action

`justmatias/rulepack/.github/actions/upgrade` upgrades the sources on a pull request's branch ([workflow](/guides/run-in-github-actions/#automate-upgrades)). Every release moves the `v<major>` tag.

| Input | Default |
| --- | --- |
| `sources` | Every git source. Names separated by spaces upgrade only those. |

It commits and pushes with the checkout's branch and token. It pushes nothing when nothing changed, and fails if someone pushed during the run or if it runs outside a pull request.

## Agent hooks

### `rulepack hook install`

```text
rulepack hook install --harness NAME [--global] [--dry-run]
```

| Flag | Effect |
| --- | --- |
| `--harness NAME` | Required, once: `claude`, `codex`, `cursor` or `antigravity`. |
| `--global` | Writes the user's settings instead of the project's. |
| `--dry-run` | Prints the file path and the change as a diff, and writes nothing. |

| `NAME` | Project file (at the Git root, else the current folder) | User file (`--global`) |
| --- | --- | --- |
| `claude` | `.claude/settings.json` | `~/.claude/settings.json` |
| `codex` | `.codex/hooks.json` | `~/.codex/hooks.json` |
| `cursor` | `.cursor/hooks.json` | `~/.cursor/hooks.json` |
| `antigravity` | `.agents/hooks.json` | `~/.gemini/config/hooks.json` |

It creates a missing file, or adds only the missing hooks. Other settings, hooks, matchers and the order of keys stay, as do the file's indentation and line endings, though each value of a rewritten file goes on its own line. A symlinked file keeps its link and its target is updated. A `rulepack hook` command already registered for an event, including in `.claude/settings.local.json` or under another event, is left as it is and reported; check it with `rulepack hook doctor`. When the other scope registers the same event, it warns and still installs, so the agent may run that hook more than once.

The exit code is 0 on success, whether or not anything changed. It is 1 when a file cannot be read, is not valid JSON, has an unexpected shape or cannot be written: the file stays unchanged and the command prints any missing hooks to add by hand. It is 2 for a usage error.

### `rulepack hook uninstall`

```text
rulepack hook uninstall --harness NAME [--global] [--dry-run]
```

The flags and settings files are those of [`rulepack hook install`](#rulepack-hook-install). For `claude` without `--global`, it covers both `.claude/settings.json` and `.claude/settings.local.json`.

It removes every hook whose command runs `rulepack hook`, including one with options such as `--min-severity` or one added by hand such as `uv run rulepack hook stop`. A matcher group, event, `hooks` key or Antigravity hook set goes only when this removal empties it. Other settings and hooks stay, with the order of keys, indentation and line endings, though each value of a rewritten file goes on its own line. The file is never deleted, and a symlinked file keeps its link. A command that joins `rulepack hook` to another command with `&&`, `||`, `;`, `|`, `&`, a newline or a carriage return is left and reported, as is one with a command substitution (`$(...)` or backticks, also inside double quotes); remove the rulepack part by hand. When the other scope still registers a rulepack hook, it warns and names the file.

The exit code is 0 on success, including when there is nothing to remove. It is 1 when a file of the chosen scope cannot be read, is not valid JSON or has an unexpected shape, and then no file changes. It is also 1 when a file cannot be written; the other files are still processed. It is 2 for a usage error.

### `rulepack hook post-edit` and `rulepack hook stop`

`rulepack hook post-edit` and `rulepack hook stop` read a Claude Code, Codex, Cursor or Antigravity hook payload on stdin. Post-edit scans the edited files. Stop scans the files that differ from `HEAD`, including untracked ones; before the first commit it scans the staged and untracked files. Outside a Git repository, stop exits silently without scanning. When there is nothing to scan, stop returns without loading packs, so it does not report a broken or unlocked pack.

For [Antigravity](/quick-starts/agent-hooks/#antigravity-agentshooksjson), configure `.agents/hooks.json` with a grouped `PostToolUse` matcher for `write_file` and `edit_file` and a flat `Stop` handler. Both exit 0. Post-edit returns the original `result` plus findings in `overwriteResult` on stdout, skipping failed edits and payloads without a result. Stop returns `decision` set to `continue` and a bounded `reason` only for new findings outside a continuation. Scan failures never request a retry.

For Claude Code and Codex, when a completed scan returns findings meeting the event's minimum severity (`--min-severity`, default `error` for `post-edit` and `warning` for `stop`) or an engine error such as a broken rule or malformed ast-grep output, the hook writes the findings it has not yet reported in this session, or the diagnostics, to stderr and exits 2 so the agent can show them to the model. Filtered-only scans exit 0 silently without interrupting the agent; pass `--min-severity hint` to retain full feedback. When the payload signals a continuation (`stop_hook_active: true` or `loop_count > 0`), `stop` exits 0 silently without scanning so automatic corrections run at most once per turn. With a session ID, `post-edit` and `stop` report each finding once per session and project. Findings left out of a bounded report stay unreported, so a later report includes them. If a project's history cannot be saved, the hook still reports and warns, and a later report may repeat that project's findings. [Agent hooks](/learn/agent-hooks/#session-attribution) explains when a finding is reported again.

For a Cursor payload, `post-edit` exits 0 and returns `additional_context` JSON on stdout. `stop` exits 0 and returns `followup_message` JSON on stdout, which Cursor submits as the next user message. `conversation_id` is the session key when `session_id` is absent. Wire `post-edit` to `postToolUse` with a matcher for file edits. `afterFileEdit` has no response the agent reads, so `post-edit` skips the scan there and `stop` reports the findings.

The report has [one line per finding](/learn/agent-hooks/#agent-hook): engine errors first, then findings by severity, path and line. It is bounded to 600 characters for `post-edit` and 1600 characters for `stop`. When output is omitted or truncated, the report names the `rulepack lint` command (with `--personal-rules` when personal rules exist) to retrieve full details.

If either hook times out or cannot run lint (for example, because of an invalid payload, a missing pack or a missing ast-grep), it warns on stderr and exits 0 when it has nothing to report. All projects in a `post-edit` run share the same start time. If a later project fails, the hook stops scanning, warns on stderr that the scan is incomplete, and prints any new findings or diagnostics from completed projects. When it prints those results, Claude Code and Codex exit 2. Cursor exits 0 and does not show that stderr warning to the agent. A locked commit missing from the cache is fetched within the fixed 10-second hook budget. Keep the agent's hook timeout above 10 seconds.

Hooks run when the project has a `.rulepack.toml` or the user has a `~/.config/rulepack/lint/rules/` directory; outside a Git repository, only `post-edit` scans. Place personal ast-grep rule YAML files in that directory. Hooks scan with those rules alongside repo rules and selected packs. An active project rule with the same ID takes precedence. To stop hooks, run [`rulepack hook uninstall`](#rulepack-hook-uninstall). Personal rules are excluded from `rulepack lint` by default; pass `rulepack lint --personal-rules` to include them on demand.
