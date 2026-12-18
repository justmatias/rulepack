---
title: "Write checks for your repo"
---

Packs share checks across repos. For a rule only this repo needs, keep the check in the repo itself. Local checks run next to the selected packs' checks, and a local check replaces a pack check with the same ID. A check in a file that ast-grep skips, such as one listed in a `.ignore` or `.gitignore` file, replaces nothing.

## Layout

Rulepack looks for the repo's own checks in `lint/`, next to `.rulepack.toml`:

```text
lint/
├── rules/          # one ast-grep rule per YAML file
└── rule-tests/     # the tests for those rules
```

`rulepack init --local-checks` creates `lint/rules/` for a new layout. Create `lint/rule-tests/` when adding your first test. The folder can't be moved: if your config still sets `checks_dir` from an older release, move the checks into `lint/` and delete the setting.

## Write a check

A check is an [ast-grep rule](https://ast-grep.github.io/guide/rule-config.html). Save this as `lint/rules/no-print.yml`:

```yaml
id: no-print
language: python
severity: error
message: Use logging instead of print.
rule:
  pattern: print($$$ARGS)
```

Rule and rule test IDs must be non-empty YAML strings. Quote IDs such as `"0123"` and `"false"` so YAML reads them as strings.

## Test it

A rule test lists code the check must accept and code it must report. Save this as `lint/rule-tests/no-print-test.yml`, with the same `id`:

```yaml
id: no-print
valid:
  - logger.info("ready")
invalid:
  - print("ready")
```

Save this ast-grep configuration as `lint/sgconfig.yml` so ast-grep can find the local rules and tests.

```yaml
ruleDirs: [rules]
testConfigs:
  - testDir: rule-tests
```

With the ast-grep CLI on your PATH, run the local tests and scan the repository.

```bash
ast-grep test --config lint/sgconfig.yml --skip-snapshot-tests
rulepack lint
```

The scan reports each match with its file and line, and fails at every severity, warnings included:

```text
error[no-print]: Use logging instead of print.
  ┌─ app.py:1:1
  │
1 │ print("hi")
  │ ^^^^^^^^^^^
```

`rulepack config --rules` lists every active rule with its origin, so you can confirm the local check is loaded and see which pack checks it replaces.

## Exclude invalid fixtures

If you keep intentionally invalid files in the repository, exclude them from scans in `.rulepack.toml`.

```toml
[scan]
exclude = ["tests/fixtures/invalid/**"]
```

When migrating from `[fixtures].invalid`, remove that section and add the paths to `[scan].exclude`. Exclusions are globs. Use `/invalid/**` to skip only the root-level directory and `/bad.py` to skip only the root-level file.

## Utilities and custom languages

For ast-grep features the default layout doesn't cover, such as `utilDirs`, `customLanguages` or extra rule folders, add an `sgconfig.yml` to `lint/`. rulepack uses it instead of the default layout ([reference](/reference/#configuration)).

## Share the checks

When another repo wants the same checks, move them into a pack source: [Write a pack](/writing-a-pack/).
