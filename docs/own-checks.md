# Write checks for your repo

Packs share checks across repos. For a rule only this repo needs, keep the check in the repo itself. Local checks run next to the selected packs' checks, and a local check replaces a pack check with the same ID.

## Layout

By default rulepack looks in `lint/`:

```text
lint/
├── rules/          # one ast-grep rule per YAML file
└── rule-tests/     # the tests for those rules
```

`rulepack init --checks-dir lint` creates both folders. To use another folder, set `checks_dir` in `.rulepack.toml`:

```toml
checks_dir = "checks"
```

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

Run the tests, then the whole lint:

```bash
rulepack lint --only test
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

## Prove a check fires on real files

Rule tests cover snippets. To check that a rule fires on a whole file, with your path filters and the selected packs, list the file under `[fixtures]`:

```toml
[fixtures]
invalid = ["tests/fixtures/invalid"]
```

The main scan skips these paths. The `fixtures` step scans them with the same checks and fails when a listed file produces no finding, or a listed folder holds no file that does.

## Utilities and custom languages

For ast-grep features the default layout doesn't cover, such as `utilDirs`, `customLanguages` or extra rule folders, add an `sgconfig.yml` to the checks folder. rulepack uses it instead of the default layout ([reference](reference.md#configuration)).

### Load native custom parsers

Register your parser under `customLanguages` in the project config. By default, ast-grep skips native parsers until you trust that config. A rule that requires a skipped parser can cause the entire scan or rule test command to fail. Review the config and parser library first, since the library runs with your permissions. Then approve the config in an interactive terminal ([ast-grep's custom language guide](https://ast-grep.github.io/advanced/custom-language#enable-custom-language-loading)).

```bash
uvx --from 'ast-grep-cli>=0.51' ast-grep scan --config lint/sgconfig.yml --custom-languages trust
```

When there are no selected packs, `rulepack lint` passes the project config directly to ast-grep. Saved trust applies to that config's canonical path on the machine running lint and stays in effect after edits to the config or library.

When rulepack includes selected packs or an agent hook includes [personal rules](agent-hooks.md#personal-rules), it writes a merged config at a new temporary path. The project's saved trust does not carry over, so ast-grep skips the libraries. Rulepack does not expose an opt-in for the merged config.

In CI or other unattended runs that also use rulepack, keep native custom rules and their parser registrations in a separate config outside `checks_dir`, with its own rule and test directories. Run ast-grep directly for that config. Configure file selection and reporting separately for these commands, since they read only the supplied ast-grep config. Use `--custom-languages allow` only on reviewed configurations and libraries from trusted checkouts. Skip these commands on untrusted pull requests.

```bash
uvx --from 'ast-grep-cli>=0.51' ast-grep scan --config native-checks/sgconfig.yml --custom-languages allow
uvx --from 'ast-grep-cli>=0.51' ast-grep test --config native-checks/sgconfig.yml --custom-languages allow
```

## Share the checks

When another repo wants the same checks, move them into a pack source: [Write a pack](writing-a-pack.md).
