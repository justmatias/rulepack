---
title: "Configuration"
---

rulepack reads `.rulepack.toml`, found by walking up from the current directory to the git root, so commands work from any folder in the repo. Paths in the file are relative to it. Unknown keys are an error, so a typo fails loudly instead of being ignored. The [configuration reference](/reference/#configuration) lists every key and its default.

Save `.rulepack.toml`, `rulepack.lock`, pack manifests (`packs.toml`) and ast-grep rule and config files as UTF-8. If a file contains invalid UTF-8, rulepack names the file and exits with code 2.

A typical config:

```toml
packs = ["team/python-core", "team/testing"]

[sources.team]
git = "https://github.com/your-org/rules"
ref = "v1.0.0"

[pack_overrides]
disable = ["no-module-docstring"]

[scan]
exclude = ["migrations/**"]
```

In both `.rulepack.toml` and `rulepack.lock`, neither `git` nor `ref` may start with a hyphen (`-`).

## Select packs

Each entry in `packs` uses the form `<source>/<pack>` and must name a source declared under `[sources]`. `<source>/*` selects every pack the source offers, including packs a later version adds. Change the selection with the CLI, which checks the names against the source and updates the lock:

```bash
rulepack packs add team/testing
rulepack packs remove team/testing
rulepack packs add 'team/*'   # quote it so the shell does not expand it
```

`rulepack packs list` shows every pack and check the sources offer. [Pack sources and the lockfile](/packs/) covers declaring sources and updating their pins.

## Override a check

Turn a pack check off or change its severity without leaving the pack:

```toml
[pack_overrides]
disable = ["no-module-docstring"]
severity = { no-sleep-in-tests = "warning" }
```

Naming a check that no selected pack defines is an error. Lowering a check to `warning` keeps it visible, but the scan still fails on it: rulepack fails at every severity.

## Choose which files to scan

```toml
[scan]
exclude = ["migrations/**", "vendor/**"]   # globs every scan skips
```

By default the scan covers the whole repo, hidden folders included, and respects ast-grep's ignore files such as `.gitignore`. `--changed`, `--files`, and agent hooks keep only files whose extensions the loaded rules cover, so a Markdown edit does not start ast-grep when every active rule is Python. They keep every file when a rule language is unknown or `sgconfig.yml` sets `languageGlobs` or `languageInjections`.

## Compare against another branch

`rulepack lint --changed` and the stop hook compare against the remote's default branch, read from `origin/HEAD`. When the clone did not record it, they fall back to `origin/main`, then `main`. Set it with `git remote set-head origin --auto`, or pick a ref for one scan:

```sh
rulepack lint --changed --base-ref origin/develop
```

## Agent hooks

Hooks use a fixed 10-second budget so they can stop, report partial results and exit before the agent's own hook timeout. Keep the agent's hook timeout above 10 seconds. See [agent hooks](/agent-hooks/).

## See the resolved config

`rulepack config` prints every value and where it came from, a default or the file. Add `--rules` to list every rule lint runs, with its origin and severity, or the reason it is inactive:

```console
$ rulepack config --rules
...
no-module-docstring [team/python-core@<commit>]  disabled by pack_overrides.disable
no-print [lint/rules/no-print.yml]  error
no-sleep-in-tests [team/testing@<commit>]  warning
```

Use it when a check doesn't fire, or fires when you expected it off.
