# Configuration

rulepack reads `.rulepack.toml`, found by walking up from the current directory to the git root, so commands work from any folder in the repo. Paths in the file are relative to it. Unknown keys are an error, so a typo fails loudly instead of being ignored. The [configuration reference](reference.md#configuration) lists every key and its default.

Save `.rulepack.toml`, `rulepack.lock`, pack manifests (`packs.toml`) and ast-grep rule and config files as UTF-8. If a file contains invalid UTF-8, rulepack names the file and exits with code 2.

A typical config:

```toml
packs = ["mstack/python-core", "mstack/testing"]

[sources.mstack]
git = "https://github.com/justmatias/mstack"
ref = "v8.6.0"

[pack_overrides]
disable = ["no-module-docstring"]

[scan]
exclude = ["migrations/**"]
```

In both `.rulepack.toml` and `rulepack.lock`, neither `git` nor `ref` may start with a hyphen (`-`).

## Select packs

Each entry in `packs` uses the form `<source>/<pack>` and must name a source declared under `[sources]`. `<source>/*` selects every pack the source offers, including packs a later version adds. Change the selection with the CLI, which checks the names against the source and updates the lock:

```bash
rulepack packs add mstack/testing
rulepack packs remove mstack/testing
rulepack packs add 'mstack/*'   # quote it so the shell does not expand it
```

`rulepack packs list` shows every pack and check the sources offer. [Pack sources and the lockfile](packs.md) covers declaring sources and updating their pins.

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
extensions = [".py"]                       # limits --changed, --files and agent hooks
```

By default the scan covers the whole repo, hidden folders included, and respects ast-grep's ignore files such as `.gitignore`.

## Compare against another branch

`rulepack lint --changed` scans the files changed against `[changed] base_ref`:

```toml
[changed]
base_ref = "origin/develop"   # default: origin/main
```

## Tune agent hooks

```toml
[hooks]
enabled = true   # false turns the agent hooks off for this repo
timeout = 10.0   # seconds a hook may run before it lets the agent continue
```

See [agent hooks](agent-hooks.md).

## See the resolved config

`rulepack config` prints every value and where it came from, a default or the file. Add `--rules` to list every rule lint runs, with its origin and severity, or the reason it is inactive:

```console
$ rulepack config --rules
...
no-module-docstring [mstack/python-core@ac466cc...]  disabled by pack_overrides.disable
no-print [lint/rules/no-print.yml]  error
no-sleep-in-tests [mstack/testing@ac466cc...]  warning
```

Use it when a check doesn't fire, or fires when you expected it off.
